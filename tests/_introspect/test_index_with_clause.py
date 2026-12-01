import pytest

from pgmig._introspect.indexes import _strip_with_clause


@pytest.mark.parametrize(
    ("definition", "options", "expected"),
    [
        # No storage parameters: nothing to cut.
        ("CREATE INDEX i ON public.t USING btree (a)", [], "CREATE INDEX i ON public.t USING btree (a)"),
        # Bare and quoted values, several parameters, a trailing WHERE kept intact.
        (
            "CREATE INDEX i ON public.t USING gin (a) WITH (fastupdate='off', gin_pending_list_limit='64') WHERE (b > 0)",
            ["fastupdate=off", "gin_pending_list_limit=64"],
            "CREATE INDEX i ON public.t USING gin (a) WHERE (b > 0)",
        ),
        (
            "CREATE INDEX i ON public.t USING gist (a) WITH (buffering=auto)",
            ["buffering=auto"],
            "CREATE INDEX i ON public.t USING gist (a)",
        ),
        # A quote and a backslash in a value are doubled in the deparsed literal.
        (r"CREATE INDEX i ON public.t (a) WITH (x='it''s \\')", ["x=it's \\"], "CREATE INDEX i ON public.t (a)"),
        # The clause is not where the options say: the definition comes back whole.
        ("CREATE INDEX i ON public.t (a)", ["fillfactor=80"], "CREATE INDEX i ON public.t (a)"),
        (
            "CREATE INDEX i ON public.t (a) WITH (fillfactor='90')",
            ["fillfactor=80"],
            "CREATE INDEX i ON public.t (a) WITH (fillfactor='90')",
        ),
    ],
)
def test_strip_with_clause(definition: str, options: list[str], expected: str) -> None:
    """
    The WITH (...) clause is cut only when it matches reloptions exactly; otherwise the
    definition is returned unchanged (an options change then falls back to drop + create).
    """
    assert _strip_with_clause(definition, options) == expected
