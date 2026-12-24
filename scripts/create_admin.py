# Run inside `odoo shell` (see scripts/create-admin.sh). Reads its input from environment variables
# so the password never appears on a command line.
import os

from odoo import Command

login = os.environ['TALLY_ADMIN_LOGIN'].strip()
name = os.environ.get('TALLY_ADMIN_NAME', '').strip() or login
password = os.environ['TALLY_ADMIN_PASSWORD']

group_xmlids = [
    'base.group_system',                  # Settings: Administration
    'tally_mode.group_tally_admin',       # Tally Mode: Administrator (can alter past vouchers)
    'account.group_account_manager',      # Invoicing / Accounting: Administrator
    'stock.group_stock_manager',          # Inventory: Administrator
    'sales_team.group_sale_manager',      # Sales: Administrator
    'purchase.group_purchase_manager',    # Purchase: Administrator
    'point_of_sale.group_pos_manager',    # Point of Sale: Administrator
]
groups = [env.ref(x, raise_if_not_found=False) for x in group_xmlids]
group_ids = [g.id for g in groups if g]

Users = env['res.users'].with_context(no_reset_password=True, active_test=False)
company = env['res.company'].search([], limit=1, order='id')
user = Users.search([('login', '=', login)], limit=1)
if user:
    user.write({'active': True, 'group_ids': [Command.link(gid) for gid in group_ids]})
    action = 'updated'
else:
    user = Users.create({
        'name': name, 'login': login,
        'email': login if '@' in login else False,
        'company_id': company.id, 'company_ids': [Command.set(env['res.company'].search([]).ids)],
        'group_ids': [Command.set(group_ids)],
    })
    action = 'created'
user.password = password
env.cr.commit()
print(f'Admin user {login!r} {action}. Sign in at /web/login with this login and the password you typed.')
