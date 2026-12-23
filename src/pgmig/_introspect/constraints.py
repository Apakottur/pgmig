from pgmig._introspect._context import context
from pgmig._introspect._core import Loader
from pgmig._introspect._rows import IntrospectionRowWithSchema
from pgmig._keys import IndexKey, RelationKey
from pgmig._models import Constraint


class _ConstraintRow(IntrospectionRowWithSchema):
    table_name: str
    con_name: str
    con_def: str
    con_type: str
    con_deferrable: bool
    con_deferred: bool
    con_columns: list[str] | None
    con_dependency_columns: list[str] | None
    con_index_dependency_columns: list[str] | None
    con_comment: str | None
    con_referenced_table_schema: str | None
    con_referenced_table_name: str | None
    con_referenced_index_schema: str | None
    con_referenced_index_name: str | None


class ConstraintsLoader(Loader[_ConstraintRow]):
    """
    Constraints (primary key, unique, check, and exclusion). Foreign keys are routed to their
    own bucket on the table.
    """

    file_name = "constraints.sql"
    model = _ConstraintRow

    @classmethod
    def process_rows(cls, rows: list[_ConstraintRow]) -> None:
        for con_row in rows:
            constraint = Constraint(
                name=con_row.con_name,
                definition=con_row.con_def,
                contype=con_row.con_type,
                columns=con_row.con_columns or [],
                dependency_columns=frozenset(con_row.con_dependency_columns or ()),
                index_dependency_columns=frozenset(con_row.con_index_dependency_columns or ()),
                comment=con_row.con_comment,
                deferrable=con_row.con_deferrable,
                deferred=con_row.con_deferred,
                referenced_table=(
                    RelationKey(con_row.con_referenced_table_schema, con_row.con_referenced_table_name)
                    if con_row.con_referenced_table_schema is not None and con_row.con_referenced_table_name is not None
                    else None
                ),
                referenced_index=(
                    IndexKey(con_row.con_referenced_index_schema, con_row.con_referenced_index_name)
                    if con_row.con_referenced_index_schema is not None and con_row.con_referenced_index_name is not None
                    else None
                ),
            )
            table = (
                context().db_introspection_result.schema_by_name[con_row.schema_name].table_by_name[con_row.table_name]
            )
            if constraint.is_foreign_key:
                table.foreign_key_by_name[con_row.con_name] = constraint
            else:
                table.constraint_by_name[con_row.con_name] = constraint
