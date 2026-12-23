from collections.abc import Iterator

from pgmig._diff._context import context
from pgmig._diff._core import (
    Phase,
    Statement,
    ctx_iter_table_pairs,
    diff_comment_statements,
    diff_renamable,
    match_renamable,
    removed_columns,
    without_column_removal_cascades,
)
from pgmig._models import Index, Table
from pgmig._sql import ident, literal, qualified

# Storage parameters ALTER INDEX ... SET accepts but that only take effect at build time:
# BRIN reads pages_per_range from its metapage, so changing it needs a rebuild to mean anything.
_REBUILD_ONLY_OPTIONS = frozenset({"pages_per_range"})


def _split_options(options: tuple[str, ...]) -> dict[str, str]:
    """
    Split pg_class.reloptions entries ("key=value") into a key -> value map.
    """
    return dict(option.split("=", 1) for option in options)


def _alter_options_statements(schema_name: str, src: Index, dst: Index) -> list[str] | None:
    """
    The ALTER INDEX statements turning `src`'s storage parameters into `dst`'s, or None when
    the two differ elsewhere too (or in a build-time-only parameter) and need a rebuild.
    """
    if src.definition_without_options != dst.definition_without_options:
        return None
    src_options = _split_options(src.options)
    dst_options = _split_options(dst.options)
    changed = {key for key in src_options.keys() | dst_options.keys() if src_options.get(key) != dst_options.get(key)}
    if changed & _REBUILD_ONLY_OPTIONS:
        return None

    name = qualified(schema_name, src.name)
    statements = []
    if to_reset := sorted(changed - dst_options.keys()):
        statements.append(f"ALTER INDEX {name} RESET ({', '.join(to_reset)});")
    if to_set := sorted(changed & dst_options.keys()):
        assignments = ", ".join(f"{key} = {literal(dst_options[key])}" for key in to_set)
        statements.append(f"ALTER INDEX {name} SET ({assignments});")
    return statements


def _render_create_index(definition: str, *, concurrently: bool) -> str:
    """
    Terminate an index definition, inserting CONCURRENTLY after the INDEX keyword when
    asked. `definition` is opaque pg_get_indexdef output beginning CREATE [UNIQUE] INDEX,
    so the keyword is the one structured anchor to insert at.
    """
    if concurrently:
        head, _, tail = definition.partition("INDEX ")
        definition = f"{head}INDEX CONCURRENTLY {tail}"
    return f"{definition};"


def _extract_option_alters(
    schema_name: str, src: dict[str, Index], dst: dict[str, Index]
) -> tuple[dict[str, Index], dict[str, Index], list[str]]:
    """
    Pull out the same-named indexes differing only in their storage parameters, removing each
    from (copies of) the maps. They are altered in place: far cheaper than a rebuild, and it
    keeps the index usable throughout.
    """
    alters: list[str] = []
    src_rest = dict(src)
    dst_rest = dict(dst)
    for name in sorted(src.keys() & dst.keys()):
        if src[name].definition == dst[name].definition:
            continue
        statements = _alter_options_statements(schema_name, src[name], dst[name])
        if statements is not None:
            alters.extend(statements)
            del src_rest[name]
            del dst_rest[name]
    return src_rest, dst_rest, alters


def removed_index_names(schema_name: str, src_table: Table, dst_table: Table) -> set[str]:
    """
    The source table's standalone indexes this run removes: dropped (possibly to be recreated
    under the same name), or cascaded away by a column removal. Mirrors `generate`.
    """
    src_indexes = without_column_removal_cascades(src_table.index_by_name, removed_columns(src_table, dst_table))
    src_rest, dst_rest, _alters = _extract_option_alters(schema_name, src_indexes, dst_table.index_by_name)
    dropped = match_renamable(src_rest, dst_rest, key=lambda index: index.canonical).dropped
    return (src_table.index_by_name.keys() - src_indexes.keys()) | dropped.keys()


def diff_index_statements(schema_name: str, src: dict[str, Index], dst: dict[str, Index]) -> list[str]:
    """
    Diff one relation's indexes into ordered migration SQL: drops first (frees names),
    then renames, then in-place storage-parameter changes, then creates, then comment syncs. Honors context().index_concurrently.
    Shared by the table and materialized-view index generators.
    """
    # The rename key is each index's name-independent canonical form. Drops and creates carry
    # CONCURRENTLY when requested; a rename is ALTER INDEX and cannot be concurrent.
    concurrently = context().index_concurrently
    drop_keyword = "DROP INDEX CONCURRENTLY" if concurrently else "DROP INDEX"

    src_rest, dst_rest, alters = _extract_option_alters(schema_name, src, dst)
    drops, renames, creates, recreated, renamed_from = diff_renamable(
        src_rest,
        dst_rest,
        key=lambda index: index.canonical,
        render_drop=lambda name: f"{drop_keyword} {qualified(schema_name, name)};",
        render_rename=lambda old, new: f"ALTER INDEX {qualified(schema_name, old)} RENAME TO {ident(new)};",
        render_create=lambda _name, index: _render_create_index(index.definition, concurrently=concurrently),
    )

    comments = diff_comment_statements(
        schema_name, src, dst, kind="INDEX", recreated=recreated, renamed_from=renamed_from
    )
    return [*drops, *renames, *alters, *creates, *comments]


def generate() -> Iterator[Statement]:
    """
    Generate the migration SQL of standalone indexes (create, drop, rename).
    """
    for schema_name, _table_name, src_table, dst_table in ctx_iter_table_pairs():
        # Table dropped: its indexes are dropped with it.
        if dst_table is None:
            continue

        # An index over a column removed this run is already gone by the INDEX phase. An index
        # always cascades (it depends on every column it names, expressions and predicate
        # included), so unlike a constraint it never blocks the removal.
        src_indexes = without_column_removal_cascades(
            src_table.index_by_name if src_table else {}, removed_columns(src_table, dst_table)
        )
        for sql in diff_index_statements(schema_name, src_indexes, dst_table.index_by_name):
            yield Statement(Phase.INDEX, sql)
