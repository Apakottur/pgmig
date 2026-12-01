from collections.abc import Mapping
from typing import Protocol

from pgmig._introspect._context import context
from pgmig._introspect._core import Loader
from pgmig._introspect._rows import IntrospectionRowWithSchema
from pgmig._models import Index, Schema


class _HasIndexes(Protocol):
    """
    Any object owning an index map. Declared as a read-only property so a plain (frozen)
    dataclass attribute satisfies it -- the loader only mutates the dict in place, never
    reassigns the attribute itself.
    """

    @property
    def index_by_name(self) -> dict[str, Index]: ...


def _strip_with_clause(definition: str, options: list[str]) -> str:
    """
    Cut the WITH (...) storage-parameter clause out of a pg_get_indexdef definition.

    `options` is pg_class.reloptions in stored order, which is the order pg_get_indexdef prints
    them in, each value either bare or as a quoted literal. The clause is matched exactly against
    them; if it is not found as expected, the definition comes back whole, which only makes an
    options-only change a drop and create rather than an in-place ALTER.
    """
    if not options:
        return definition
    keys_values = [option.split("=", 1) for option in options]
    start = definition.find(f" WITH ({keys_values[0][0]}=")
    if start == -1:
        return definition
    pos = start + len(" WITH (")
    for index, (key, value) in enumerate(keys_values):
        separator = ")" if index == len(keys_values) - 1 else ", "
        quoted = "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"
        for rendered in (f"{key}={value}{separator}", f"{key}={quoted}{separator}"):
            if definition.startswith(rendered, pos):
                pos += len(rendered)
                break
        else:
            return definition
    return definition[:start] + definition[pos:]


class _IndexRow(IntrospectionRowWithSchema):
    relation_name: str  # the table or matview the index sits on
    index_name: str
    index_def: str
    index_canonical: str
    index_dependency_columns: list[str] | None
    index_options: list[str] | None
    index_is_partitioned: bool
    index_comment: str | None


class IndexesLoader(Loader[_IndexRow]):
    """
    Indexes on tables (standalone only; constraint-backed indexes are excluded).
    """

    file_name = "indexes.sql"
    model = _IndexRow

    @classmethod
    def get_relations(cls, schema: Schema) -> Mapping[str, _HasIndexes]:
        """
        Get the schema's relations that own the indexes, by name.
        """
        return schema.table_by_name

    @classmethod
    def process_rows(cls, rows: list[_IndexRow]) -> None:
        for row in rows:
            schema = context().db_introspection_result.schema_by_name[row.schema_name]
            relation = cls.get_relations(schema)[row.relation_name]
            relation.index_by_name[row.index_name] = Index(
                name=row.index_name,
                definition=row.index_def,
                canonical=row.index_canonical,
                dependency_columns=frozenset(row.index_dependency_columns or ()),
                options=tuple(sorted(row.index_options or ())),
                # A partitioned-parent index rejects ALTER INDEX ... SET: keep its WITH clause in,
                # so an options change compares unequal and is dropped and recreated.
                definition_without_options=(
                    row.index_def
                    if row.index_is_partitioned
                    else _strip_with_clause(row.index_def, row.index_options or [])
                ),
                comment=row.index_comment,
            )
