# Odoo 20 Community + Cybrosys accounting kit + the Tally-mode add-ons.
FROM odoo:20

USER root
# qifparse is needed by base_accounting_kit and is not in the Odoo image.
# It is vendored (pure Python) so the image builds without network access.
COPY vendor/python/qifparse /usr/lib/python3/dist-packages/qifparse
COPY vendor/addons /mnt/vendor-addons
COPY addons /mnt/extra-addons
COPY config/odoo.conf /etc/odoo/odoo.conf
RUN chown -R odoo:odoo /mnt/vendor-addons /mnt/extra-addons /etc/odoo/odoo.conf
USER odoo
