import labd


def test_package_exposes_its_version() -> None:
    assert labd.__version__ == "0.2.0"
