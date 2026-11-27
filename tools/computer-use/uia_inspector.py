"""Windows UI Automation (UIA) Inspector nativo em pure ctypes (zero dependências externas).

Inspeciona botões, menus, abas, campos de texto e controles nativos de qualquer janela
do Windows sem precisar de screenshot, retornando referências [ref=u1] e coordenadas
exatas do centro físico (x, y) para clique determinístico pelo SolComputerUse.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import re
import unicodedata
import uuid
from typing import Any, Optional


_CLSID_CUIAUTOMATION = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
_IID_IUIAUTOMATION = "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"
_TREESCOPE_SUBTREE = 4

# Mapeamento oficial UIA_*ControlTypeId (UIAutomationClient.h)
_CONTROL_TYPE_NAMES: dict[int, str] = {
    50000: "Button",
    50002: "CheckBox",
    50003: "ComboBox",
    50004: "Edit",
    50005: "Hyperlink",
    50007: "ListItem",
    50009: "Menu",
    50011: "MenuItem",
    50013: "RadioButton",
    50015: "Slider",
    50016: "Spinner",
    50018: "Tab",
    50019: "TabItem",
    50021: "ToolBar",
    50024: "TreeItem",
    50031: "SplitButton",
}

_INTERACTIVE_CONTROL_TYPES = frozenset(_CONTROL_TYPE_NAMES.keys())
_INPUT_CONTROL_TYPES = frozenset({50003, 50004, 50015, 50016})


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _parse_guid(guid_str: str) -> _GUID:
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), uuid.UUID(guid_str).bytes_le, 16)
    return g


def _vcall(obj_ptr: ctypes.c_void_p, slot: int, restype: Any, *args_spec: tuple[Any, Any]) -> Any:
    vtable = ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    argtypes = [ctypes.c_void_p] + [t for t, _ in args_spec]
    values = [obj_ptr] + [v for _, v in args_spec]
    fn = ctypes.WINFUNCTYPE(restype, *argtypes)(vtable[slot])
    return fn(*values)


def _release(ptr: Optional[ctypes.c_void_p]) -> None:
    if ptr and ptr.value:
        try:
            _vcall(ptr, 2, ctypes.c_ulong)
        except Exception:
            pass
        ptr.value = None


def _normalize_text(text: str) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    decomposed = unicodedata.normalize("NFD", raw)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip().lower()


def inspect_hwnd(hwnd: int, max_elements: int = 60, max_scan: int = 600) -> list[dict[str, Any]]:
    """Inspeciona a árvore UI Automation da janela Windows (HWND) e devolve controles clicáveis."""
    if not hwnd or int(hwnd) <= 0:
        return []

    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID),
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None

    oleaut32 = ctypes.WinDLL("oleaut32")
    oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
    oleaut32.SysFreeString.restype = None

    co_hr = ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
    should_uninit = co_hr in (0, 1)

    p_uia = ctypes.c_void_p()
    p_root = ctypes.c_void_p()
    p_cond = ctypes.c_void_p()
    p_arr = ctypes.c_void_p()

    controls: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, int, int]] = set()

    try:
        clsid = _parse_guid(_CLSID_CUIAUTOMATION)
        iid = _parse_guid(_IID_IUIAUTOMATION)
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(p_uia))
        if hr != 0 or not p_uia.value:
            return []

        # IUIAutomation::ElementFromHandle (slot 6)
        hr = _vcall(
            p_uia, 6, ctypes.c_long,
            (wintypes.HWND, int(hwnd)),
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_root)),
        )
        if hr != 0 or not p_root.value:
            return []

        # IUIAutomation::CreateTrueCondition (slot 21)
        hr = _vcall(
            p_uia, 21, ctypes.c_long,
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_cond)),
        )
        if hr != 0 or not p_cond.value:
            return []

        # IUIAutomationElement::FindAll (slot 6)
        hr = _vcall(
            p_root, 6, ctypes.c_long,
            (ctypes.c_int, _TREESCOPE_SUBTREE),
            (ctypes.c_void_p, p_cond),
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(p_arr)),
        )
        if hr != 0 or not p_arr.value:
            return []

        # IUIAutomationElementArray::get_Length (slot 3)
        total = ctypes.c_int(0)
        hr = _vcall(p_arr, 3, ctypes.c_long, (ctypes.POINTER(ctypes.c_int), ctypes.byref(total)))
        if hr != 0 or total.value <= 0:
            return []

        scan_limit = min(total.value, max(100, int(max_scan)))
        cap = max(1, int(max_elements))

        for idx in range(scan_limit):
            if len(controls) >= cap:
                break
            child = ctypes.c_void_p()
            try:
                # IUIAutomationElementArray::GetElement (slot 4)
                hr_el = _vcall(
                    p_arr, 4, ctypes.c_long,
                    (ctypes.c_int, idx),
                    (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(child)),
                )
                if hr_el != 0 or not child.value:
                    continue

                # CurrentControlType (slot 21)
                ct = ctypes.c_int(0)
                if _vcall(child, 21, ctypes.c_long, (ctypes.POINTER(ctypes.c_int), ctypes.byref(ct))) != 0:
                    continue
                if ct.value not in _INTERACTIVE_CONTROL_TYPES:
                    continue

                # CurrentIsEnabled (slot 28) & CurrentIsOffscreen (slot 38)
                is_enabled = wintypes.BOOL(1)
                _vcall(child, 28, ctypes.c_long, (ctypes.POINTER(wintypes.BOOL), ctypes.byref(is_enabled)))
                if not is_enabled.value:
                    continue

                is_offscreen = wintypes.BOOL(0)
                _vcall(child, 38, ctypes.c_long, (ctypes.POINTER(wintypes.BOOL), ctypes.byref(is_offscreen)))
                if is_offscreen.value:
                    continue

                # CurrentBoundingRectangle (slot 43)
                rc = wintypes.RECT()
                if _vcall(child, 43, ctypes.c_long, (ctypes.POINTER(wintypes.RECT), ctypes.byref(rc))) != 0:
                    continue
                width = rc.right - rc.left
                height = rc.bottom - rc.top
                if width < 4 or height < 4:
                    continue

                # CurrentName (slot 23)
                name_bstr = ctypes.c_void_p()
                name = ""
                if _vcall(child, 23, ctypes.c_long, (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(name_bstr))) == 0 and name_bstr.value:
                    try:
                        name = re.sub(r"\s+", " ", ctypes.wstring_at(name_bstr)).strip()[:100]
                    finally:
                        oleaut32.SysFreeString(name_bstr)

                # CurrentAutomationId (slot 29)
                aid_bstr = ctypes.c_void_p()
                automation_id = ""
                if _vcall(child, 29, ctypes.c_long, (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(aid_bstr))) == 0 and aid_bstr.value:
                    try:
                        automation_id = ctypes.wstring_at(aid_bstr).strip()[:80]
                    finally:
                        oleaut32.SysFreeString(aid_bstr)

                if not name and not automation_id and ct.value not in _INPUT_CONTROL_TYPES:
                    continue

                cx = int(rc.left + width // 2)
                cy = int(rc.top + height // 2)
                if cx < -10000 or cy < -10000:
                    continue
                ct_name = _CONTROL_TYPE_NAMES.get(ct.value, f"Control({ct.value})")
                dedup_key = (ct_name, name.lower(), cx // 8, cy // 8)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                controls.append({
                    "ref": f"u{len(controls) + 1}",
                    "control_type": ct_name,
                    "name": name,
                    "automation_id": automation_id,
                    "x": cx,
                    "y": cy,
                    "width": int(width),
                    "height": int(height),
                })
            finally:
                _release(child)
    except Exception:
        return controls
    finally:
        _release(p_arr)
        _release(p_cond)
        _release(p_root)
        _release(p_uia)
        if should_uninit:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass

    return controls


def format_ui_tree(window_title: str, hwnd: int, controls: list[dict[str, Any]]) -> str:
    """Formata a lista de controles UIA em texto enxuto para consumo pelo modelo."""
    lines = [
        f"Janela: {window_title} ({hex(int(hwnd))})",
        f"Controles interativos detectados via Windows UI Automation: {len(controls)}",
        "",
    ]
    for item in controls:
        label = item.get("name") or item.get("automation_id") or "(sem rótulo)"
        aid = item.get("automation_id")
        aid_part = f" [id={aid}]" if aid and aid != label else ""
        lines.append(
            f"  [ref={item['ref']}] <{item['control_type']}> \"{label}\"{aid_part} @ ({item['x']}, {item['y']})"
        )
    return "\n".join(lines)


def find_ui_target(controls: list[dict[str, Any]], target: str) -> Optional[dict[str, Any]]:
    """Encontra o controle alvo por referência ('u1', '[ref=u1]'), automation_id ou nome visível."""
    raw = str(target or "").strip()
    if not raw or not controls:
        return None

    ref_match = re.match(r"^\[?\s*(?:ref\s*=\s*)?(u\d+)\s*\]?$", raw, flags=re.IGNORECASE)
    if ref_match:
        ref_key = ref_match.group(1).lower()
        for item in controls:
            if str(item.get("ref", "")).lower() == ref_key:
                return item
        return None

    query_norm = _normalize_text(raw)
    if not query_norm:
        return None
    query_words = [w for w in query_norm.split(" ") if len(w) >= 2]

    best_item: Optional[dict[str, Any]] = None
    best_score = 0.0

    for item in controls:
        name_norm = _normalize_text(item.get("name", ""))
        aid_norm = _normalize_text(item.get("automation_id", ""))
        fields = [f for f in (name_norm, aid_norm) if f]
        if not fields:
            continue

        score = 0.0
        for f in fields:
            if f == query_norm:
                score = max(score, 120.0)
            elif f.startswith(query_norm):
                score = max(score, 95.0 - min(25.0, (len(f) - len(query_norm)) * 0.25))
            elif query_norm in f:
                score = max(score, 75.0 - min(30.0, (len(f) - len(query_norm)) * 0.2))
            elif len(query_words) >= 2 and all(w in f for w in query_words):
                score = max(score, 60.0 - min(20.0, (len(f) - len(query_norm)) * 0.15))

        if score <= 0.0:
            continue
        if item.get("control_type") in ("Button", "MenuItem", "TabItem", "Hyperlink", "SplitButton"):
            score += 10.0

        if score > best_score:
            best_score = score
            best_item = item

    return best_item
