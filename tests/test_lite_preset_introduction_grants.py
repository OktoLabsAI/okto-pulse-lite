"""The Lite transition manifests describe the effective built-in preset grants."""

import pytest

from core.domain.permissions import (
    LITE_SPEC_REOPEN_PERMISSION_INTRODUCTION_V1,
    LITE_SPEC_REVIEW_VALIDATION_PERMISSION_INTRODUCTION_V1,
    LITE_SPEC_START_PERMISSION_INTRODUCTION_V1,
    PermissionSet,
    get_builtin_presets,
)


@pytest.mark.parametrize(
    ("manifest", "granted_presets"),
    [
        (LITE_SPEC_REOPEN_PERMISSION_INTRODUCTION_V1, {"Full Control"}),
        (LITE_SPEC_START_PERMISSION_INTRODUCTION_V1, {"Full Control"}),
        (LITE_SPEC_REVIEW_VALIDATION_PERMISSION_INTRODUCTION_V1, {"Full Control", "Validator"}),
    ],
    ids=("reopen", "start", "review-validation"),
)
def test_spec_transition_manifest_matches_published_catalog(manifest, granted_presets):
    leaf, = manifest.leaves
    for preset in get_builtin_presets():
        name = preset["name"]
        effective = PermissionSet(preset["flags"])
        assert effective.has(leaf) is (name in granted_presets), name
        assert (leaf in manifest.grants_for(name)) is effective.has(leaf), name
