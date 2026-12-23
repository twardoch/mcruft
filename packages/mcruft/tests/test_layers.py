# this_file: packages/mcruft/tests/test_layers.py
"""Check that PDF layers stay hidden when pages are extracted or combined."""

import pytest
from mcruft.engines.lib import engine
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NameObject,
    NullObject,
    NumberObject,
    StreamObject,
    TextStringObject,
)

pdfium = pytest.importorskip("pypdfium2")


def names(**values):
    return DictionaryObject({NameObject(f"/{key}"): value for key, value in values.items()})


def layered(path, config):
    """Write a page with one black square in the only layer; `config` lists it under /ON or /OFF."""
    with PdfWriter() as writer:
        page = writer.add_blank_page(20, 20)
        layer = writer._add_object(names(Type=NameObject("/OCG"), Name=TextStringObject("L")))
        content = StreamObject()
        content.set_data(b"/OC /L BDC 0 0 20 20 re f EMC")
        page[NameObject("/Contents")] = writer._add_object(content)
        page[NameObject("/Resources")] = names(Properties=names(L=layer))
        state = {
            key: ArrayObject([layer]) if key != "BaseState" else NameObject(value)
            for key, value in config.items()
        }
        writer.root_object[NameObject("/OCProperties")] = names(
            OCGs=ArrayObject([layer]), D=names(Order=ArrayObject([layer]), **state)
        )
        writer.write(path)
    return path


HIDDEN = {"OFF": True}
HIDDEN_BY_BASE = {"BaseState": "/OFF"}
VISIBLE = {}
VISIBLE_DESPITE_BASE = {"BaseState": "/OFF", "ON": True}


def painted(path):
    with pdfium.PdfDocument(path) as document:
        return [page.render().to_pil().convert("L").getextrema()[0] == 0 for page in document]


@pytest.mark.parametrize("config", [HIDDEN, HIDDEN_BY_BASE, VISIBLE, VISIBLE_DESPITE_BASE])
def test_extract_when_page_has_layer_then_visibility_is_kept(tmp_path, config):
    source, dst = layered(tmp_path / "in.pdf", config), tmp_path / "out.pdf"
    assert painted(source) == [config in (VISIBLE, VISIBLE_DESPITE_BASE)]
    engine.run("extract_pages", source, dst, policy="editable", pages=[0, 0])
    assert painted(dst) == painted(source) * 2


@pytest.mark.parametrize("first", [HIDDEN, HIDDEN_BY_BASE, VISIBLE, VISIBLE_DESPITE_BASE])
@pytest.mark.parametrize("second", [HIDDEN, HIDDEN_BY_BASE, VISIBLE, VISIBLE_DESPITE_BASE])
def test_combine_when_files_have_layers_then_each_keeps_its_visibility(tmp_path, first, second):
    parts = [layered(tmp_path / "a.pdf", first), layered(tmp_path / "b.pdf", second)]
    dst = tmp_path / "out.pdf"
    engine.run("combine", parts[0], dst, policy="editable", paths=parts)
    assert painted(dst) == painted(parts[0]) + painted(parts[1])


def rewrite(path, change):
    """Edit the layer dictionary of a finished PDF in place."""
    writer = PdfWriter(clone_from=path)
    change(writer, writer.root_object["/OCProperties"].get_object())
    writer.write(path)
    return path


def indirect_config(writer, layers):
    config = layers["/D"]
    if "/BaseState" in config:
        config[NameObject("/BaseState")] = writer._add_object(config["/BaseState"])
    config[NameObject("/OFF")] = writer._add_object(config.get("/OFF", ArrayObject()))
    layers[NameObject("/D")] = writer._add_object(config)


@pytest.mark.parametrize("first", [HIDDEN, VISIBLE])
@pytest.mark.parametrize("second", [HIDDEN, HIDDEN_BY_BASE])
def test_combine_when_layer_settings_are_indirect_then_visibility_is_kept(tmp_path, first, second):
    parts = [
        rewrite(layered(tmp_path / f"{n}.pdf", config), indirect_config)
        for n, config in enumerate((first, second))
    ]
    dst = tmp_path / "out.pdf"
    engine.run("combine", parts[0], dst, policy="editable", paths=parts)
    assert painted(dst) == [first == VISIBLE, False]


@pytest.mark.parametrize("key", ["/D", "/OCGs"])
@pytest.mark.parametrize("value", [NullObject(), NumberObject(7), ArrayObject()])
@pytest.mark.parametrize("damaged", [0, 1])
def test_combine_when_layer_settings_are_malformed_then_still_exports(
    tmp_path, key, value, damaged
):
    parts = [layered(tmp_path / f"{n}.pdf", HIDDEN) for n in range(2)]
    rewrite(parts[damaged], lambda _, layers: layers.update({NameObject(key): value}))
    dst = tmp_path / "out.pdf"
    engine.run("combine", parts[0], dst, policy="editable", paths=parts)
    assert len(painted(dst)) == 2


def test_extract_when_layer_dictionary_is_null_then_ignores_it(tmp_path):
    source, dst = layered(tmp_path / "in.pdf", VISIBLE), tmp_path / "out.pdf"
    writer = PdfWriter(clone_from=source)
    writer.root_object[NameObject("/OCProperties")] = NullObject()
    writer.write(source)
    engine.run("extract_pages", source, dst, policy="editable", pages=[0])
    assert len(painted(dst)) == 1
