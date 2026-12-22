"""Register only the approved synthetic fixture inside a test's rollback transaction."""
from sqlalchemy import insert

from app.models.persistence import TemplateRow


def ensure_template(connection, template):
    existing = connection.get_transaction()
    if existing is None:
        raise ValueError('Synthetic fixtures require an enclosing transaction')
    row = connection.execute(TemplateRow.__table__.select().where(TemplateRow.id == template.id)).mappings().first()
    values = {'id': template.id, 'version': template.version, 'name': template.name,
              'simulated': True, 'approved': False, 'fields': template.fields,
              'rules': template.rules, 'actions': template.actions}
    if row is None:
        connection.execute(insert(TemplateRow).values(**values))
    elif any(row[key] != value for key, value in values.items() if key != 'approved'):
        raise ValueError('Existing synthetic template differs from the test fixture')
    return template.id
