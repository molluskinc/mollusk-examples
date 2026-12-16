from geocode_bigquery import address_key_sql, distinct_addresses_sql, rows_to_items


class Row(dict):
    def items(self):
        return super().items()


def test_address_key_sql_single_column_matches_the_join_sql():
    expr = address_key_sql({"address": "full_address"}, "c")
    assert expr == (
        "TO_HEX(MD5(CONCAT(UPPER(TRIM(IFNULL(CAST(c.`full_address` AS STRING), ''))), '|', '', '|', '', '|', '', "
        "'|', '')))"
    )


def test_distinct_sql_skips_done_addresses():
    sql = distinct_addresses_sql("p.d.src", {"street": "st", "zip": "z"}, True, "p.d.dest")
    assert "GROUP BY address_key" in sql and "LEFT JOIN `p.d.dest`" in sql and "d.address_key IS NULL" in sql
    assert "ANY_VALUE(s.`st`) AS street" in sql


def test_rows_to_items():
    out = list(rows_to_items([Row(address_key="k1", address="10 Main St"), Row(address_key="k2", address=None)]))
    assert out == [("k1", {"address": "10 Main St"}), ("k2", None)]
