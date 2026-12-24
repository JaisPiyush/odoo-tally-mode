"""A small S3 client for Cloudflare R2 (AWS Signature Version 4), using only `requests`.

It covers what the backup needs: upload (single or multipart for large files), list,
server-side copy, delete and a bucket check. R2 uses the region "auto".
"""
import datetime
import hashlib
import hmac
import os
import urllib.parse
import xml.etree.ElementTree as ET

import requests

EMPTY_SHA256 = hashlib.sha256(b'').hexdigest()
S3_NS = '{http://s3.amazonaws.com/doc/2006-03-01/}'
SINGLE_PUT_LIMIT = 100 * 1024 * 1024        # above this, upload in parts
PART_SIZE = 64 * 1024 * 1024
COPY_LIMIT = 5 * 1024 * 1024 * 1024         # S3 CopyObject limit


class R2Error(Exception):
    pass


def _quote(value, safe='/'):
    return urllib.parse.quote(value, safe=safe + '-_.~')


class R2Client:
    def __init__(self, endpoint, bucket, access_key, secret_key, region='auto', timeout=300, session=None):
        endpoint = endpoint.rstrip('/')
        if not endpoint.startswith('https://') and not endpoint.startswith('http://'):
            endpoint = 'https://' + endpoint
        self.endpoint = endpoint
        self.host = urllib.parse.urlparse(endpoint).netloc
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.timeout = timeout
        self.session = session or requests.Session()

    @classmethod
    def for_account(cls, account_id, bucket, access_key, secret_key, **kw):
        return cls('https://%s.r2.cloudflarestorage.com' % account_id, bucket, access_key, secret_key, **kw)

    # ------------------------------------------------------------------
    # Signing
    # ------------------------------------------------------------------
    def _sign(self, method, path, query, headers, payload_hash):
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date = now.strftime('%Y%m%dT%H%M%SZ')
        date = now.strftime('%Y%m%d')
        headers = dict(headers)
        headers['host'] = self.host
        headers['x-amz-date'] = amz_date
        headers['x-amz-content-sha256'] = payload_hash
        canonical_query = '&'.join(
            '%s=%s' % (_quote(k, safe=''), _quote(str(v), safe=''))
            for k, v in sorted(query.items()))
        lower = {k.lower(): str(v).strip() for k, v in headers.items()}
        signed_names = sorted(lower)
        canonical_headers = ''.join('%s:%s\n' % (k, lower[k]) for k in signed_names)
        signed_headers = ';'.join(signed_names)
        canonical_request = '\n'.join([
            method, _quote(path), canonical_query, canonical_headers, signed_headers, payload_hash])
        scope = '%s/%s/s3/aws4_request' % (date, self.region)
        to_sign = '\n'.join(['AWS4-HMAC-SHA256', amz_date, scope,
                             hashlib.sha256(canonical_request.encode()).hexdigest()])

        def _hmac(key, msg):
            return hmac.new(key, msg.encode(), hashlib.sha256).digest()

        key = _hmac(('AWS4' + self.secret_key).encode(), date)
        key = _hmac(key, self.region)
        key = _hmac(key, 's3')
        key = _hmac(key, 'aws4_request')
        signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
        headers['Authorization'] = (
            'AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s'
            % (self.access_key, scope, signed_headers, signature))
        return headers, canonical_query

    def _request(self, method, key='', query=None, headers=None, data=b'', payload_hash=None, ok=(200,)):
        query = query or {}
        path = '/%s/%s' % (self.bucket, key) if key else '/%s' % self.bucket
        if payload_hash is None:
            payload_hash = hashlib.sha256(data).hexdigest() if isinstance(data, bytes) else 'UNSIGNED-PAYLOAD'
        signed, canonical_query = self._sign(method, path, query, headers or {}, payload_hash)
        url = self.endpoint + _quote(path) + ('?' + canonical_query if canonical_query else '')
        response = self.session.request(method, url, headers=signed, data=data, timeout=self.timeout)
        if response.status_code not in ok:
            raise R2Error('%s %s failed: HTTP %s %s' % (method, key or self.bucket, response.status_code,
                                                       _error_message(response.text)))
        return response

    # ------------------------------------------------------------------
    # Operations
    # ------------------------------------------------------------------
    def check_bucket(self):
        self._request('GET', query={'list-type': '2', 'max-keys': '1'})
        return True

    def list_keys(self, prefix):
        """[(key, size)] under prefix, following continuation tokens."""
        keys, token = [], None
        while True:
            query = {'list-type': '2', 'prefix': prefix}
            if token:
                query['continuation-token'] = token
            root = ET.fromstring(self._request('GET', query=query).content)
            for item in root.findall(S3_NS + 'Contents'):
                keys.append((item.findtext(S3_NS + 'Key'), int(item.findtext(S3_NS + 'Size') or 0)))
            if root.findtext(S3_NS + 'IsTruncated') == 'true':
                token = root.findtext(S3_NS + 'NextContinuationToken')
            else:
                return keys

    def delete(self, key):
        self._request('DELETE', key, ok=(200, 204))

    def copy(self, source_key, dest_key):
        source = '/%s/%s' % (self.bucket, _quote(source_key))
        self._request('PUT', dest_key, headers={'x-amz-copy-source': source})

    def upload_file(self, path, key, content_type='application/zip'):
        size = os.path.getsize(path)
        if size <= SINGLE_PUT_LIMIT:
            with open(path, 'rb') as f:
                data = f.read()
            self._request('PUT', key, headers={'Content-Type': content_type}, data=data)
            return size
        return self._upload_multipart(path, key, size, content_type)

    def _upload_multipart(self, path, key, size, content_type):
        root = ET.fromstring(self._request('POST', key, query={'uploads': ''},
                                           headers={'Content-Type': content_type}).content)
        upload_id = root.findtext(S3_NS + 'UploadId')
        parts = []
        try:
            with open(path, 'rb') as f:
                number = 1
                while True:
                    chunk = f.read(PART_SIZE)
                    if not chunk:
                        break
                    response = self._request('PUT', key, query={'partNumber': str(number), 'uploadId': upload_id},
                                             data=chunk)
                    parts.append((number, response.headers.get('ETag')))
                    number += 1
            body = '<CompleteMultipartUpload>%s</CompleteMultipartUpload>' % ''.join(
                '<Part><PartNumber>%d</PartNumber><ETag>%s</ETag></Part>' % (n, etag) for n, etag in parts)
            self._request('POST', key, query={'uploadId': upload_id}, data=body.encode(),
                          headers={'Content-Type': 'application/xml'})
        except Exception:
            try:
                self._request('DELETE', key, query={'uploadId': upload_id}, ok=(200, 204))
            except Exception:  # noqa: BLE001 - best effort clean-up
                pass
            raise
        return size


def _error_message(text):
    try:
        root = ET.fromstring(text)
        return '%s: %s' % (root.findtext('Code') or '', root.findtext('Message') or '')
    except ET.ParseError:
        return (text or '')[:200]
