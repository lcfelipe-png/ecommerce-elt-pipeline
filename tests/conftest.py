from pathlib import Path

import pytest

from ecommerce_elt.synthetic import generate


@pytest.fixture(scope="session")
def synthetic_dir(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("synthetic")
    generate(out, n_orders=300, seed=7, defects_per_type=4)
    return out
