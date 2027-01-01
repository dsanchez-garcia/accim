"""Fixtures of tests/parametric_and_optimisation."""
import pytest


@pytest.fixture(scope='session', autouse=True)
def patches_of_besos():
    """Patch besos before the first test, as accim does in the first study of a process.

    Many tests put a stand-in in the place of a function of besos (``run_building``, for instance) and then run a study.
    If accim had not patched that function yet, it patched the stand-in; and at the end of the test, besos had its own
    function again, marked as patched. The rest of the tests of the process ran without the patch: 17 of
    ``test_pairs_of_values.py`` failed so on 2026-12-31, after ``test_review_2026_12_31_readers.py``.
    """
    try:
        from accim.parametric_and_optimisation import patches
    except ImportError:  # Without besos no test of the folder simulates
        return
    patches._ensure_run_energyplus_copies_in_idf()
    patches._ensure_run_building_writes_all_digits()
    patches._ensure_folder_names_leave_the_seed()
