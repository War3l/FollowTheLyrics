import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["FTL_DATA_DIR"] = tempfile.mkdtemp(prefix="ftl-tests-")

import pytest
from PyQt6.QtWidgets import QApplication

from followthelyrics import i18n

i18n.set_language("fr")


@pytest.fixture(scope="session", autouse=True)
def one_application_keeps_the_bundled_font():
    yield QApplication.instance() or QApplication([])
