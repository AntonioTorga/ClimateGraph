"""The sidecar tables: station metadata, point lists, display names."""

import pandas as pd
import pytest

from ClimateGraph.utils.table_utils import (
    norm_key,
    read_table,
    resolve_column,
    strip_accents,
)


class TestReadTable:
    def test_csv(self, tmp_path):
        path = tmp_path / "t.csv"
        pd.DataFrame({"a": [1, 2]}).to_csv(path, index=False)
        assert list(read_table(path)["a"]) == [1, 2]

    def test_excel_by_suffix(self, tmp_path):
        """The same call has to serve both, since users send either."""
        path = tmp_path / "t.xlsx"
        pd.DataFrame({"a": [1, 2]}).to_excel(path, index=False)
        assert list(read_table(path)["a"]) == [1, 2]


class TestNormKey:
    @pytest.mark.parametrize("value", [104, 104.0, "104", " 104 "])
    def test_numeric_ids_collapse_to_one_form(self, value):
        """A filename stem is a string and a metadata id is often an int."""
        assert norm_key(value) == "104"

    def test_a_real_fraction_is_not_truncated(self):
        assert norm_key(10.5) == "10.5"

    def test_text_is_stripped_not_mangled(self):
        assert norm_key("  EMAUSFQ ") == "EMAUSFQ"


class TestStripAccents:
    def test_base_letters_survive(self):
        # Dropping the characters outright would give "Guaman".
        assert strip_accents("Guamaní") == "Guamani"

    def test_unaccented_text_is_untouched(self):
        assert strip_accents("El Camal") == "El Camal"


class TestResolveColumn:
    COLUMNS = ["Estacion", "LATITUD", "lon"]

    def test_the_configured_name_wins(self):
        assert resolve_column(self.COLUMNS, "name", "Estacion", ("site",)) == "Estacion"

    def test_an_alias_is_matched_case_insensitively(self):
        assert resolve_column(self.COLUMNS, "lat", None, ("latitude", "latitud")) == (
            "LATITUD"
        )

    def test_a_missing_column_names_what_was_looked_for(self):
        with pytest.raises(ValueError, match="elevation"):
            resolve_column(self.COLUMNS, "elevation", None, ("alt",))
