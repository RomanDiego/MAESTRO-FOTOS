"""
Panel de consulta de artículos con imagen (Visual Impact)
Ejecutar:  streamlit run app.py
"""
import html
import json
import math
import re
import unicodedata
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

BASE = Path(__file__).parent
MAESTRO = BASE / "maestro_articulos.json"      # exportado del sistema
EXTRAS = BASE / "articulos_extra.json"         # artículos creados aquí
FOTOS = BASE / "fotos_locales"                 # fotos subidas aquí
FOTOS.mkdir(exist_ok=True)

POR_PAGINA = 24

st.set_page_config(page_title="Consulta de Artículos", page_icon="📦", layout="wide")


# ---------- utilidades ----------
def norm(texto: str) -> str:
    """Minúsculas y sin tildes, para buscar 'operacion' y encontrar 'OPERACIÓN'."""
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def foto_local(codigo: str) -> str:
    """Si hay una foto subida para este código, devuelve su ruta como data-URI."""
    import base64
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = FOTOS / f"{codigo}.{ext}"
        if p.exists():
            mime = "jpeg" if ext in ("jpg", "jpeg") else ext
            b64 = base64.b64encode(p.read_bytes()).decode()
            return f"data:image/{mime};base64,{b64}"
    return ""


@st.cache_data(show_spinner=False)
def cargar(mtime_maestro: float, mtime_extras: float):
    datos = json.loads(MAESTRO.read_text(encoding="utf-8")) if MAESTRO.exists() else []
    extras = json.loads(EXTRAS.read_text(encoding="utf-8")) if EXTRAS.exists() else []
    for r in extras:
        r["_extra"] = True
    todos = extras + datos
    for r in todos:
        r["_buscar"] = norm(f'{r.get("codigo","")} {r.get("articulo","")} '
                            f'{r.get("marca","")} {r.get("familia","")} {r.get("linea","")}')
    return todos


def mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


def guardar_extra(nuevo: dict):
    extras = json.loads(EXTRAS.read_text(encoding="utf-8")) if EXTRAS.exists() else []
    extras = [e for e in extras if e["codigo"] != nuevo["codigo"]]
    extras.insert(0, nuevo)
    EXTRAS.write_text(json.dumps(extras, ensure_ascii=False, indent=1), encoding="utf-8")
    cargar.clear()


def buscar(datos, consulta, linea, familia):
    palabras = norm(consulta).split()
    out = []
    for r in datos:
        if linea != "Todas" and r.get("linea") != linea:
            continue
        if familia != "Todas" and r.get("familia") != familia:
            continue
        if all(p in r["_buscar"] for p in palabras):
            out.append(r)
    # los que coinciden exacto con el código van primero
    q = norm(consulta).strip()
    out.sort(key=lambda r: (norm(r.get("codigo")) != q, not norm(r.get("codigo")).startswith(q)))
    return out


def tarjeta(r) -> str:
    codigo = html.escape(r.get("codigo") or "(sin código)")
    img = foto_local(r.get("codigo", "")) or r.get("imagen", "")
    if img:
        img_html = (f'<img src="{html.escape(img, quote=True)}" loading="lazy" '
                    f'onclick="zoom(this.src)" onerror="falla(this)">')
    else:
        img_html = '<div class="sin">Sin imagen</div>'
    nuevo = '<span class="tag">NUEVO</span>' if r.get("_extra") else ""
    return f"""
    <div class="card">
      <div class="foto">{img_html}</div>
      <div class="info">
        <div class="cod">{codigo} {nuevo}</div>
        <div class="desc">{html.escape(r.get("articulo",""))}</div>
        <div class="meta">{html.escape(r.get("linea",""))}<br>
        {html.escape(r.get("familia",""))} · <b>{html.escape(r.get("marca",""))}</b></div>
      </div>
    </div>"""


CSS = """
<style>
 body{font-family:Arial,Helvetica,sans-serif;margin:0;background:transparent}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;padding:4px}
 .card{border:1px solid #ddd;border-radius:10px;overflow:hidden;background:#fff;display:flex;flex-direction:column}
 .foto{height:210px;background:#f4f4f4;display:flex;align-items:center;justify-content:center}
 .foto img{max-width:100%;max-height:100%;object-fit:contain;cursor:zoom-in}
 .sin{color:#999;font-size:14px;border:2px dashed #ccc;border-radius:8px;padding:30px 20px}
 .info{padding:10px 12px}
 .cod{font-weight:bold;color:#dc2438;font-size:14px}
 .tag{background:#1a7f37;color:#fff;font-size:10px;padding:1px 6px;border-radius:8px;margin-left:4px}
 .desc{font-size:15px;font-weight:bold;margin:4px 0;color:#222}
 .meta{font-size:12px;color:#666}
 #lb{display:none;position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:9;
     align-items:center;justify-content:center;cursor:zoom-out}
 #lb img{max-width:95%;max-height:95%}
</style>
"""
JS = """
<div id="lb" onclick="this.style.display='none'"><img id="lbimg"></div>
<script>
 function zoom(s){document.getElementById('lbimg').src=s;document.getElementById('lb').style.display='flex'}
 function falla(i){i.parentNode.innerHTML='<div class="sin">Sin imagen<br><small>(archivo no encontrado)</small></div>'}
</script>
"""


# ---------- interfaz ----------
datos = cargar(mtime(MAESTRO), mtime(EXTRAS))

st.title("📦 Consulta de artículos")

tab_consulta, tab_nuevo = st.tabs(["🔎 Consultar", "➕ Agregar artículo nuevo"])

with tab_consulta:
    consulta = st.text_input(
        "Código o descripción",
        placeholder="Ej: PE101113002  ó  cinta embalaje  ó  polo softys",
        key="q",
    )

    lineas = ["Todas"] + sorted({r.get("linea", "") for r in datos if r.get("linea")})
    with st.expander("Filtros (opcional)"):
        c1, c2 = st.columns(2)
        linea = c1.selectbox("Línea", lineas)
        base_fam = [r for r in datos if linea == "Todas" or r.get("linea") == linea]
        familias = ["Todas"] + sorted({r.get("familia", "") for r in base_fam if r.get("familia")})
        familia = c2.selectbox("Familia", familias)

    if not consulta.strip() and linea == "Todas" and familia == "Todas":
        st.info(f"Escribe un código o parte de la descripción. Maestro cargado: **{len(datos):,}** artículos.")
    else:
        res = buscar(datos, consulta, linea, familia)
        total = len(res)
        if total == 0:
            st.warning("No se encontró ningún artículo. Prueba con menos palabras o revisa el código.")
        else:
            paginas = max(1, math.ceil(total / POR_PAGINA))
            pag = 1
            if paginas > 1:
                pag = st.number_input(f"Página (de {paginas})", 1, paginas, 1)
            st.caption(f"{total:,} resultado(s)")
            lote = res[(pag - 1) * POR_PAGINA: pag * POR_PAGINA]
            filas = math.ceil(len(lote) / 4)
            alto = min(filas * 400 + 20, 1700)
            pagina_html = ("<!DOCTYPE html><meta charset='utf-8'>" + CSS +
                           '<div class="grid">' + "".join(tarjeta(r) for r in lote) +
                           "</div>" + JS)
            if hasattr(st, "iframe"):          # Streamlit reciente
                st.iframe(pagina_html, height=alto)
            else:                              # Streamlit antiguo
                components.html(pagina_html, height=alto, scrolling=True)

with tab_nuevo:
    st.write("Para mercadería que aún no está en el maestro del sistema. "
             "Queda guardada en este panel y aparece en las búsquedas con la etiqueta **NUEVO**.")
    with st.form("nuevo", clear_on_submit=True):
        a, b = st.columns(2)
        cod = a.text_input("Código *")
        desc = b.text_input("Descripción *")
        c, d_, e = st.columns(3)
        lin = c.text_input("Línea")
        fam = d_.text_input("Familia")
        mar = e.text_input("Marca")
        foto = st.file_uploader("Foto del producto", type=["jpg", "jpeg", "png", "webp"])
        ok = st.form_submit_button("Guardar artículo")
    if ok:
        cod = cod.strip()
        if not cod or not desc.strip():
            st.error("Código y descripción son obligatorios.")
        elif not re.fullmatch(r"[A-Za-z0-9_\-]+", cod):
            st.error("El código solo puede tener letras, números, guion y guion bajo.")
        else:
            if foto is not None:
                ext = foto.name.rsplit(".", 1)[-1].lower()
                (FOTOS / f"{cod}.{ext}").write_bytes(foto.getvalue())
            guardar_extra({"codigo": cod, "articulo": desc.strip().upper(),
                           "linea": lin.strip().upper(), "familia": fam.strip().upper(),
                           "marca": mar.strip().upper(), "imagen": ""})
            st.success(f"Artículo {cod} guardado.")
