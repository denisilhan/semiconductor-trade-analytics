def test_core_dependencies_import() -> None:
    import duckdb
    import pandas
    import pyarrow
    import requests

    assert duckdb.__version__
    assert pandas.__version__
    assert pyarrow.__version__
    assert requests.__version__
