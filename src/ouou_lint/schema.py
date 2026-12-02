"""JSON Schemas generated from the pydantic models, for editors and other tools.

The models stay the authority: unique keys across a file and a question ending
in "?" are checked by `validate`, not by the schema.
"""
from .guidelines import GuidelinesFile
from .score import Labels

SCHEMA_ID = 'https://json-schema.org/draft/2020-12/schema'


def _schema(model, title):
    return {'$schema': SCHEMA_ID, **model.model_json_schema(), 'title': title}


SCHEMAS = {
    'rules': lambda: _schema(GuidelinesFile, 'ouou-lint rule file'),
    'labels': lambda: _schema(Labels, 'ouou-lint labels file'),
}
