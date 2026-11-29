"""Image upload in the Custom Pattern config and options flow.

Regression suite for issue #34: an image uploaded in the ``cp_image`` step of
a Custom Pattern event was silently dropped.

Background
----------
``homeassistant.components.file_upload.process_uploaded_file`` is a context
manager that *deletes* the uploaded file when the context exits (it pops the
id from ``hass.data["file_upload"].files`` and ``rmtree``s its directory).
An upload id can therefore be read exactly once.

The Custom Pattern steps used to read the same upload id twice: once to
validate it in ``async_step_cp_image`` and once more when building / saving
the entry (``_cp_create_entry`` resp. ``_cp_save_options`` ->
``_apply_image_changes``). The second read raised
``ValueError("File does not exist")``, which ``_process_image_upload``
swallows, so no image was stored.

Unlike the other image tests in this suite, these tests do NOT mock
``process_uploaded_file``. They register a real file in a real
``FileUploadData`` instance, exactly the way ``FileUploadView`` does after an
HTTP upload, so the single-use semantics of the real context manager apply.
The milestone tests are controls that prove the upload setup itself works.
"""
from __future__ import annotations

import base64
import logging
from pathlib import Path

import pytest
from homeassistant.components.file_upload import (
    DOMAIN as FILE_UPLOAD_DOMAIN,
)
from homeassistant.components.file_upload import (
    FileUploadData,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util.ulid import ulid_hex
from pytest_homeassistant.common import MockConfigEntry

from custom_components.whenhub.config_flow import _process_image_upload
from custom_components.whenhub.const import (
    CONF_IMAGE_DELETE,
    CONF_IMAGE_MIME,
    CONF_IMAGE_PATH,
    CONF_IMAGE_UPLOAD,
    DOMAIN,
)

# Minimal PNG signature + IHDR chunk header. The integration only checks the
# suffix and the size, so the content just has to be some bytes.
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89"
)
PNG_B64 = base64.b64encode(PNG_BYTES).decode()
OLD_IMAGE_B64 = base64.b64encode(b"old-image").decode()

SWALLOWED_WARNING = "Failed to process uploaded image"

# Step inputs shared by the create and the options flow for a yearly
# "4th Thursday of November" custom pattern (after event type / category).
CP_STEPS = [
    {"cp_freq": "yearly", "cp_dtstart": "2020-01-01", "cp_interval": 1},
    {"cp_bymonth": "11", "cp_day_rule": "nth_weekday"},
    {"cp_byday_pos": "4", "cp_byday_weekday": "3"},
    {"cp_end_type": "none"},
]


# =============================================================================
# Helpers / fixtures
# =============================================================================

@pytest.fixture
async def upload(hass: HomeAssistant, tmp_path: Path):
    """Set up the real file_upload component and return an upload factory.

    ``hass.data["file_upload"]`` is normally created lazily by
    ``FileUploadView`` on the first HTTP upload. We create it the same way the
    view does (``FileUploadData(temp_dir, {})``) but point ``temp_dir`` at a
    pytest tmp folder instead of the system temp dir, then place each file at
    ``<temp_dir>/<file_id>/<filename>`` and register it in ``files``.
    """
    assert await async_setup_component(hass, FILE_UPLOAD_DOMAIN, {})
    await hass.async_block_till_done()

    temp_dir = tmp_path / "home-assistant-file_upload"
    temp_dir.mkdir()
    upload_data = FileUploadData(temp_dir, {})
    hass.data[FILE_UPLOAD_DOMAIN] = upload_data

    def _register(filename: str = "picture.png", content: bytes = PNG_BYTES) -> str:
        file_id = ulid_hex()
        file_dir = upload_data.file_dir(file_id)
        file_dir.mkdir()
        (file_dir / filename).write_bytes(content)
        upload_data.files[file_id] = filename
        return file_id

    _register.data = upload_data  # expose for assertions
    return _register


def _cp_yearly_thanksgiving() -> dict:
    """Entry data for a yearly '4th Thursday of November' custom pattern."""
    return {
        "event_type": "special",
        "special_category": "custom_pattern",
        "cp_freq": "yearly",
        "cp_dtstart": "2020-01-01",
        "cp_interval": 1,
        "cp_bymonth": 11,
        "cp_day_rule": "nth_weekday",
        "cp_byday_pos": 4,
        "cp_byday_weekday": 3,
        "cp_end_type": "none",
    }


async def _setup_cp_entry(hass: HomeAssistant, **extra_data) -> MockConfigEntry:
    """Add and set up a CP config entry, optionally with extra entry data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**_cp_yearly_thanksgiving(), **extra_data},
        title="Thanksgiving",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _walk_cp_create_flow_to_image_step(hass: HomeAssistant) -> dict:
    """Drive the config flow for a yearly CP up to the cp_image form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    for step_data in [
        {"event_type": "special"},
        {"special_category": "custom_pattern"},
        *CP_STEPS,
    ]:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], step_data
        )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "cp_image"
    return result


async def _walk_cp_options_flow_to_image_step(
    hass: HomeAssistant, entry: MockConfigEntry
) -> dict:
    """Drive the options flow of a yearly CP entry up to the cp_image form."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "cp_freq"
    for step_data in CP_STEPS:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], step_data
        )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "cp_image"
    return result


def _swallowed_warnings(caplog) -> list[str]:
    return [
        rec.getMessage()
        for rec in caplog.records
        if rec.levelno == logging.WARNING and SWALLOWED_WARNING in rec.getMessage()
    ]


# =============================================================================
# Custom Pattern: create flow
# =============================================================================

@pytest.mark.asyncio
async def test_cp_create_flow_upload_is_stored(hass: HomeAssistant, upload, caplog):
    """Creating a CP with an uploaded image stores image_data / image_mime."""
    caplog.set_level(logging.WARNING, logger="custom_components.whenhub")
    result = await _walk_cp_create_flow_to_image_step(hass)

    file_id = upload()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_IMAGE_UPLOAD: file_id}
    )

    # The real context manager consumed the upload (proves it was not mocked).
    assert not upload.data.has_file(file_id)
    warnings = _swallowed_warnings(caplog)

    assert result["type"] == FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert CONF_IMAGE_UPLOAD not in data
    assert data.get("image_data") == PNG_B64, (
        "uploaded image was not stored in the CP entry; "
        f"swallowed warnings: {warnings}"
    )
    assert data.get(CONF_IMAGE_MIME) == "image/png"
    assert warnings == [], f"upload was read a second time: {warnings}"


@pytest.mark.asyncio
async def test_cp_create_flow_unsupported_file_type_shows_error(
    hass: HomeAssistant, upload
):
    """An unsupported file type re-shows cp_image with image_upload_failed."""
    result = await _walk_cp_create_flow_to_image_step(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_IMAGE_UPLOAD: upload(filename="document.pdf", content=b"%PDF-1.4")},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "cp_image"
    assert result["errors"] == {"base": "image_upload_failed"}

    # The form stays usable: submitting without an upload creates the entry.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert "image_data" not in result["data"]
    assert CONF_IMAGE_UPLOAD not in result["data"]


# =============================================================================
# Custom Pattern: options flow
# =============================================================================

@pytest.mark.asyncio
async def test_cp_options_flow_upload_is_stored(hass: HomeAssistant, upload, caplog):
    """Editing a CP and uploading an image stores it in the entry data."""
    entry = await _setup_cp_entry(hass)
    assert "image_data" not in entry.data

    caplog.set_level(logging.WARNING, logger="custom_components.whenhub")
    result = await _walk_cp_options_flow_to_image_step(hass, entry)

    file_id = upload()
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_IMAGE_UPLOAD: file_id}
    )
    await hass.async_block_till_done()

    assert not upload.data.has_file(file_id)
    warnings = _swallowed_warnings(caplog)

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert CONF_IMAGE_UPLOAD not in entry.data
    assert CONF_IMAGE_DELETE not in entry.data
    assert entry.data.get("image_data") == PNG_B64, (
        "uploaded image was not stored in the CP entry; "
        f"swallowed warnings: {warnings}"
    )
    assert entry.data.get(CONF_IMAGE_MIME) == "image/png"
    assert warnings == [], f"upload was read a second time: {warnings}"


@pytest.mark.asyncio
async def test_cp_options_flow_upload_replaces_existing_image(
    hass: HomeAssistant, upload
):
    """Replacing an existing CP image with a new upload stores the new image."""
    entry = await _setup_cp_entry(
        hass, image_data=OLD_IMAGE_B64, image_mime="image/jpeg"
    )
    result = await _walk_cp_options_flow_to_image_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_IMAGE_UPLOAD: upload(), CONF_IMAGE_DELETE: False}
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data.get("image_data") == PNG_B64, (
        "new upload was dropped, old image silently kept"
        if entry.data.get("image_data") == OLD_IMAGE_B64
        else "image_data unexpected"
    )
    assert entry.data.get(CONF_IMAGE_MIME) == "image/png"
    assert CONF_IMAGE_DELETE not in entry.data


@pytest.mark.asyncio
async def test_cp_options_flow_delete_clears_existing_image(hass: HomeAssistant):
    """Checking the delete box removes the stored image, MIME type and path."""
    entry = await _setup_cp_entry(
        hass, image_data=OLD_IMAGE_B64, image_mime="image/jpeg"
    )
    result = await _walk_cp_options_flow_to_image_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_IMAGE_PATH: "/local/old.jpg", CONF_IMAGE_DELETE: True},
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data.get("image_data") is None
    assert entry.data.get(CONF_IMAGE_MIME) is None
    assert entry.data.get(CONF_IMAGE_PATH) == ""
    assert CONF_IMAGE_DELETE not in entry.data
    assert CONF_IMAGE_UPLOAD not in entry.data


@pytest.mark.asyncio
async def test_cp_options_flow_delete_with_upload_deletes_image(
    hass: HomeAssistant, upload
):
    """Delete box checked together with a new upload: delete wins.

    This matches ``_apply_image_changes``, which every other options step
    uses: a checked delete box clears image_data, image_mime and image_path
    and the upload submitted in the same form is ignored. Explicitly asking
    to remove the image is treated as the stronger intent.
    """
    entry = await _setup_cp_entry(
        hass, image_data=OLD_IMAGE_B64, image_mime="image/jpeg"
    )
    result = await _walk_cp_options_flow_to_image_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_IMAGE_UPLOAD: upload(), CONF_IMAGE_DELETE: True}
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data.get("image_data") is None
    assert entry.data.get(CONF_IMAGE_MIME) is None
    assert entry.data.get(CONF_IMAGE_PATH) == ""
    assert CONF_IMAGE_DELETE not in entry.data
    assert CONF_IMAGE_UPLOAD not in entry.data


# =============================================================================
# Controls: same real file_upload setup, other event type (milestone)
# =============================================================================

@pytest.mark.asyncio
async def test_milestone_create_flow_upload_is_stored(
    hass: HomeAssistant, upload, caplog
):
    """Control: milestone reads the upload once, so the image is stored."""
    caplog.set_level(logging.WARNING, logger="custom_components.whenhub")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"event_type": "milestone"}
    )
    assert result["step_id"] == "milestone"

    file_id = upload()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"target_date": "2026-12-31", "image_path": "", CONF_IMAGE_UPLOAD: file_id},
    )

    assert not upload.data.has_file(file_id)
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"].get("image_data") == PNG_B64
    assert result["data"].get(CONF_IMAGE_MIME) == "image/png"
    assert _swallowed_warnings(caplog) == []


@pytest.mark.asyncio
async def test_milestone_options_flow_upload_is_stored(
    hass: HomeAssistant, upload, caplog
):
    """Control: milestone options flow stores a new upload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"event_type": "milestone", "target_date": "2026-12-31", "image_path": ""},
        title="Projektabgabe",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    caplog.set_level(logging.WARNING, logger="custom_components.whenhub")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "milestone_options"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"target_date": "2026-12-31", "image_path": "", CONF_IMAGE_UPLOAD: upload()},
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data.get("image_data") == PNG_B64
    assert entry.data.get(CONF_IMAGE_MIME) == "image/png"
    assert _swallowed_warnings(caplog) == []


# =============================================================================
# Mechanism: an upload id can only be read once
# =============================================================================

@pytest.mark.asyncio
async def test_process_image_upload_consumes_upload_id(
    hass: HomeAssistant, upload, caplog
):
    """Documents the HA contract the CP steps must respect.

    The first read returns the data and deletes the file; a second read with
    the same id finds nothing and _process_image_upload swallows the
    ValueError, returning (None, None, None). This pins down WHY each flow
    step must read an upload id only once.
    """
    caplog.set_level(logging.WARNING, logger="custom_components.whenhub")
    file_id = upload()
    file_dir = upload.data.file_dir(file_id)
    user_input = {CONF_IMAGE_UPLOAD: file_id}

    first = _process_image_upload(hass, user_input)
    assert first == (PNG_B64, "image/png", None)
    assert not upload.data.has_file(file_id)
    assert not file_dir.exists()

    second = _process_image_upload(hass, user_input)
    assert second == (None, None, None)
    assert _swallowed_warnings(caplog) == [f"{SWALLOWED_WARNING}: File does not exist"]
