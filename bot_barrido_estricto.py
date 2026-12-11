#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=============================================================================
BOT EXTRA: BARRIDO LENTO ESTRICTO UNIVERSITARIO (PORTAL IPF)
Autor: Jimmy Stebym Rosero Barrera <jiroserob@unal.edu.co>
Licencia: PolyForm Noncommercial 1.0.0 con descargo de responsabilidad (ver LICENSE)
=============================================================================
Herramienta complementaria para ejecutar un barrido pausado (anti-429) de
prácticas profesionales/universitarias en las 4 áreas técnicas del perfil
(Datos/IA, Automatización/Software, Mantenimiento/Energía/Procesos y
Física/Metrología/Instrumentación/Minería/Petróleo).

Características:
- Reutiliza al 100 % los filtros estrictos de bot_practicas.py (lista negra
  dura en título/URL/descripción, exclusión SENA/técnico-solo/lectiva,
  exclusión Senior/+2 años, lista blanca positiva universitaria, frescura
  <= 30 días, coherencia de ciudad y alertas de inglés B2+/C1 o certs pagas).
- Deduplica por URL canónica e ID de oferta contra uno o varios archivos
  previos (.md o .json) pasados con --dedup-file.
- Prioriza en 3 niveles: Antioquia -> Remoto/Híbrido Colombia -> Nacional
  técnico universitario fuerte.
- Exporta JSON y reporte Markdown ordenado listo para revisar y postular.
"""

import argparse
import json
import os
import re
import time
from datetime import date

import requests

import bot_practicas as bp
import convocatorias_institucionales as ci
from firma import encabezado_bot

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT_JSON = os.path.join(BASE_DIR, "vacantes_barrido_estricto.json")
DEFAULT_OUT_MD = os.path.join(BASE_DIR, "reporte_barrido_estricto.md")

# Señales técnicas universitarias fuertes que justifican conservar una vacante presencial
# en otra ciudad de Colombia en el barrido personalizado extendido.
NATIONAL_TECH_UNIVERSITY_RE = re.compile(
    r"\b(?:"
    r"fisic[a-z]*|physics|metrolog[a-z]*|instrumentacion|automatizacion|\bplc\b|\bscada\b|"
    r"energia|solar|fotovoltaic[a-z]*|renovable[a-z]*|mineria|petroleo|oleoducto|hidrocarburos|"
    r"mantenimiento|confiabilidad|electromecanic[a-z]*|electric[a-z]*|mecatronic[a-z]*|electronic[a-z]*|"
    r"ciencia\s+de\s+datos|analitica\s+de\s+datos|analisis\s+de\s+datos|data\s+scien|machine\s+learning|\bia\b|genai|"
    r"desarrollo\s+de\s+software|software\s+engineer|developer|python|\bsql\b|power\s*bi|transformacion\s+digital|mejora\s+continua|"
    r"procesos\s+e\s+ingenieria|manufactura|optica|materiales|cuantic[a-z]*|semiconductor[a-z]*"
    r")\b",
    re.IGNORECASE,
)

ID_PATTERNS = (
    (r"linkedin\.com/jobs/view/(?:[^/?#]*-)?(\d{8,12})", "li"),
    (r"magneto365\.com/co/empleos/[^/?#]*-(\d{6,9})", "mg"),
    (r"elempleo\.com/co/ofertas-trabajo/[^/?#]*-(\d{8,12})", "ee"),
    (r"computrabajo\.com/ofertas-de-trabajo/[^/?#]*-([A-F0-9]{16,40})", "ct"),
    (r"myworkdayjobs\.com/.+?_(R[\w-]+|JR[\w-]+|\d{5,})", "wd"),
    (r"smartrecruiters\.com/[^/]+/(\d{10,20})", "sr"),
)

ALL_SOURCES = ("magneto", "computrabajo", "elempleo", "workday", "smartrecruiters", "pandape", "rss", "linkedin")


def job_id_token(url):
    """Extrae un identificador estable por plataforma (li/mg/ee/ct/wd/sr) desde la URL."""
    u = str(url or "")
    for pat, prefix in ID_PATTERNS:
        m = re.search(pat, u, re.IGNORECASE)
        if m:
            val = m.group(1).upper() if prefix in ("ct", "wd") else m.group(1)
            return f"{prefix}:{val}"
    return None


def extract_existing_fingerprints(paths):
    """Lee archivos .md o .json previos y devuelve (urls_canonicas, ids_plataforma) para deduplicar."""
    urls = set()
    ids = set()
    for path in paths or []:
        if not path or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        for m in re.finditer(r"https?://[^\s\)\]>\"']+", text):
            u = m.group(0).rstrip(".,;:")
            c = bp.canonical_job_url(u)
            if c:
                urls.add(c)
            urls.add(u.lower().rstrip("/"))
            tok = job_id_token(u)
            if tok:
                ids.add(tok)
    return urls, ids


def is_already_seen(url, existing_urls, existing_ids):
    """True si la URL o su ID de plataforma ya figura en los archivos de deduplicación."""
    c = bp.canonical_job_url(url)
    if c and c in existing_urls:
        return True
    if str(url or "").lower().rstrip("/") in existing_urls:
        return True
    tok = job_id_token(url)
    return bool(tok and tok in existing_ids)


def scrape_linkedin_slow(query, location, f_tpr="r259200", max_pages=1, pause_scale=1.0):
    """Consulta la API pública de LinkedIn Jobs de forma pausada con reintento ante HTTP 429."""
    results = []
    headers = {
        "User-Agent": bp.HEADERS["User-Agent"],
        "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
    }
    for page in range(max_pages):
        params = {
            "keywords": query,
            "location": location,
            "f_TPR": f_tpr,
            "start": page * 25,
        }
        try:
            r = requests.get(
                "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
                params=params,
                headers=headers,
                timeout=12,
            )
            if r.status_code == 429:
                time.sleep(4.0 * pause_scale)
                continue
            if r.status_code != 200:
                break
            cards = re.findall(r'<div class="base-card[^"]*".*?</li>', r.text, re.DOTALL)
            if not cards:
                cards = re.findall(r'<li[^>]*>(.*?)</li>', r.text, re.DOTALL)
            for card in cards:
                link_m = re.search(r'href="(https://[^"]*linkedin\.com/jobs/view/[^"?]+)', card)
                title_m = re.search(r'base-search-card__title[^>]*>(.*?)</h', card, re.DOTALL)
                comp_m = re.search(r'base-search-card__subtitle[^>]*>(.*?)</h', card, re.DOTALL)
                loc_m = re.search(r'job-search-card__location[^>]*>(.*?)</span', card, re.DOTALL)
                dt_m = re.search(r'datetime="(\d{4}-\d{2}-\d{2})"', card)
                if not link_m or not title_m:
                    continue
                results.append({
                    "titulo": bp.html_to_text(title_m.group(1)),
                    "empresa": bp.html_to_text(comp_m.group(1)) if comp_m else "Empresa",
                    "ubicacion": bp.html_to_text(loc_m.group(1)) if loc_m else location,
                    "url": link_m.group(1).split("?")[0],
                    "fecha_publicacion": dt_m.group(1) if dt_m else "Reciente",
                    "fuente": "LinkedIn Jobs",
                    "tipo_empleo": "Práctica",
                })
        except Exception:
            pass
        time.sleep(1.6 * pause_scale)
    return results


CO_EXTENDED_LOC_RE = re.compile(
    r"\b(?:"
    r"colombia|cundinamarca|santander|bolivar|valle\s+del\s+cauca|atlantico|tolima|huila|"
    r"caldas|risaralda|quindio|boyaca|meta|cesar|cordoba|magdalena|narino|cauca|casanare|"
    r"madrid|mosquera|funza|cajica|zipaquira|giron|floridablanca|dosquebradas|sibate|facatativa"
    r")\b",
    re.IGNORECASE,
)

def is_in_extended_colombia_geo(job, solo_antioquia=False):
    """Evalúa cobertura geográfica del barrido estricto:
    - Antioquia (cualquier modalidad)
    - Remoto / Híbrido Colombia
    - Resto de Colombia presencial solo si es rol técnico universitario fuerte (salvo --solo-antioquia).
    """
    bp.validate_and_fix_city_coherence(job)
    loc_norm = bp.normalize_match_text(job.get("ubicacion", ""))
    if bp.NON_COLOMBIA_LOCATION_RE.search(loc_norm) or "internacional" in loc_norm:
        return False
    if solo_antioquia:
        if bp.LOCAL_LOCATION_RE.search(str(job.get("ubicacion", ""))):
            return True
        details = " ".join(str(job.get(k, "")) for k in ("titulo", "ubicacion", "modalidad", "resumen_fuente", "descripcion_fuente"))
        return bool(bp.REMOTE_MODALITY_RE.search(details))

    if bp.is_in_target_location(job):
        return True
    is_co = (
        bool(CO_EXTENDED_LOC_RE.search(loc_norm))
        or any(re.search(r"\b" + re.escape(city) + r"\b", loc_norm) for city, _ in bp.NON_ANTIOQUIA_CO_CITIES)
    )
    if not is_co:
        return False
    title_norm = bp.normalize_match_text(job.get("titulo", ""))
    return bool(NATIONAL_TECH_UNIVERSITY_RE.search(title_norm) and bp.is_strong_technical_university_role(job))


def classify_geo_tier(job):
    """Clasifica una vacante aprobada en su nivel de prioridad geográfica."""
    ubic = str(job.get("ubicacion") or "")
    if bp.LOCAL_LOCATION_RE.search(ubic):
        return "1_ANTIOQUIA"
    if bp.REMOTE_MODALITY_RE.search(f"{ubic} {job.get('alcance_geografico', '')}"):
        return "2_REMOTO_CO"
    return "3_NACIONAL_TECNICO"


def render_markdown_report(jobs, fecha_iso=None):
    """Genera un reporte Markdown ordenado por prioridad geográfica con enlaces y alertas."""
    fecha_iso = fecha_iso or date.today().isoformat()
    tiers = (
        ("1_ANTIOQUIA", "Prioridad 1 — Medellín y Antioquia"),
        ("2_REMOTO_CO", "Prioridad 2 — Remoto / Híbrido Colombia"),
        ("3_NACIONAL_TECNICO", "Prioridad 3 — Nacional Técnico Universitario Fuerte"),
    )
    lines = [
        f"# Barrido Estricto Universitario ({fecha_iso})",
        "",
        f"> **Total verificadas:** **{len(jobs)}** vacantes universitarias técnicas frescas (≤ {bp.MAX_DIAS_PUBLICACION} días).",
        "",
    ]
    if not jobs:
        lines.append("_Sin vacantes nuevas estrictas en esta ejecución._")
        return "\n".join(lines) + "\n"

    idx = 1
    for tier_key, tier_title in tiers:
        sub = [j for j in jobs if j.get("tier_geo") == tier_key]
        if not sub:
            continue
        lines.append(f"## {tier_title} ({len(sub)})")
        lines.append("")
        lines.append("| # | Empresa | Cargo | Área | Ciudad | Salario / Cierre / Alertas y Enlace |")
        lines.append("| :- | :--- | :--- | :--- | :--- | :--- |")
        for j in sub:
            meta = []
            if j.get("compensacion"):
                meta.append(f"**{j['compensacion']}**")
            if j.get("fecha_cierre_iso"):
                meta.append(f"Cierra **{j['fecha_cierre_iso']}**")
            elif j.get("fecha_publicacion") and j.get("fecha_publicacion") != "Reciente":
                meta.append(f"Pub. {j['fecha_publicacion']}")
            for alerta in j.get("alertas_requisitos") or []:
                meta.append(f"⚠️ {alerta}")
            meta_txt = " · ".join(meta)
            link_txt = f"[Postular ({j.get('fuente', 'Enlace').split('·')[0].strip()})]({j['url']})"
            col_final = f"{meta_txt} — {link_txt}" if meta_txt else link_txt
            lines.append(
                f"| **{idx}** | **{j.get('empresa', '')}** | {j.get('titulo', '')} | "
                f"{j.get('rama_principal', '')} | {j.get('ubicacion', '')} | {col_final} |"
            )
            idx += 1
        lines.append("")
    return "\n".join(lines)


def collect_candidates(sources, existing_urls, existing_ids, pause_scale=1.0):
    """Recorre lentamente las fuentes habilitadas devolviendo solo ofertas nuevas no vistas."""
    candidates = {}

    def add_pool(jobs, label):
        added = 0
        for j in jobs or []:
            u = str(j.get("url") or "").strip()
            if not u or not u.startswith("http"):
                continue
            if is_already_seen(u, existing_urls, existing_ids):
                continue
            key = job_id_token(u) or bp.canonical_job_url(u)
            if not key or key in candidates:
                continue
            candidates[key] = dict(j)
            added += 1
        print(f"    [{label}] {len(jobs or [])} leídas -> +{added} nuevas", flush=True)

    if "magneto" in sources:
        print("\n[*] Barriendo Magneto365 API despacio...", flush=True)
        for q in (
            "practicante ingenieria", "practicante datos", "practicante analitica",
            "practicante automatizacion", "practicante mantenimiento", "practicante energia",
            "practicante metrologia", "practicante fisica", "practicante software",
            "practicante mejora continua", "practicante transformacion digital",
            "practicante mineria", "practicante electromecanica", "practicante instrumentacion",
            "practicante universitario",
        ):
            add_pool(bp.scrape_magneto_query(q, pages=2), f"Magneto '{q}'")
            time.sleep(0.5 * pause_scale)

    if "computrabajo" in sources:
        print("\n[*] Barriendo Computrabajo despacio...", flush=True)
        for q in (
            "practicante universitario", "practicante ingenieria", "practicante datos",
            "practicante analitica", "practicante automatizacion", "practicante software",
            "practicante mantenimiento", "practicante energia", "practicante instrumentacion",
            "practicante metrologia", "practicante mejora continua", "practicante transformacion digital",
        ):
            add_pool(bp.scrape_computrabajo_query(q, pages=1, scope="antioquia"), f"CT-Ant '{q}'")
            time.sleep(0.7 * pause_scale)
        for q in (
            "practicante datos remoto", "practicante ingenieria remoto",
            "practicante automatizacion", "practicante instrumentacion",
            "practicante metrologia", "practicante mineria", "practicante petroleo",
            "practicante energia solar", "practicante mantenimiento universitario",
        ):
            add_pool(bp.scrape_computrabajo_query(q, pages=1, scope="colombia"), f"CT-Nac '{q}'")
            time.sleep(0.7 * pause_scale)

    if "elempleo" in sources:
        print("\n[*] Barriendo ElEmpleo despacio...", flush=True)
        for q in ("practicante ingenieria", "practicante datos", "practicante automatizacion", "practicante mantenimiento", "practicante software", "practicante energia"):
            add_pool(bp.scrape_elempleo_query(q, scope="medellin", pages=1), f"ElEmpleo-MDE '{q}'")
            time.sleep(0.8 * pause_scale)
        for q in ("practicante ingenieria fisica", "practicante instrumentacion", "practicante petroleo", "practicante mineria", "practicante ciencia de datos"):
            add_pool(bp.scrape_elempleo_query(q, scope="colombia", pages=1), f"ElEmpleo-CO '{q}'")
            time.sleep(0.8 * pause_scale)

    if "workday" in sources:
        print("\n[*] Barriendo portales Workday corporativos despacio...", flush=True)
        for p in bp.load_json(bp.PORTALES_WORKDAY_PATH) or []:
            add_pool(bp.scrape_workday_portal(p), f"Workday {p.get('empresa', '')}")
            time.sleep(0.4 * pause_scale)

    if "smartrecruiters" in sources:
        print("\n[*] Barriendo SmartRecruiters (CO) despacio...", flush=True)
        for comp_tuple in bp.SMARTRECRUITERS_COMPANIES:
            add_pool(bp.scrape_smartrecruiters_company(comp_tuple), f"SR {comp_tuple[1]}")
            time.sleep(0.4 * pause_scale)

    if "pandape" in sources:
        print("\n[*] Barriendo Pandapé despacio...", flush=True)
        for p in bp.load_json(bp.PORTALES_PANDAPE_PATH) or []:
            add_pool(bp.scrape_pandape_portal(p), f"Pandapé {p.get('empresa', '')}")
            time.sleep(0.4 * pause_scale)

    if "rss" in sources:
        print("\n[*] Barriendo convocatorias RSS universitarias...", flush=True)
        add_pool(ci.scrape_convocatorias_institucionales(bp.load_json(bp.FUENTES_PATH)), "RSS Universitarios")

    if "linkedin" in sources:
        print("\n[*] Barriendo LinkedIn reciente (72h / 7d) despacio...", flush=True)
        for q, loc, tpr in (
            ("practicante", "Medellín, Antioquia, Colombia", "r259200"),
            ("intern", "Medellín, Antioquia, Colombia", "r259200"),
            ("practicante datos OR analitica OR python OR BI", "Medellín, Antioquia, Colombia", "r604800"),
            ("practicante automatizacion OR mantenimiento OR energia", "Medellín, Antioquia, Colombia", "r604800"),
            ("practicante ingenieria OR datos OR mantenimiento OR automatizacion OR energia", "Colombia", "r259200"),
            ("intern data OR software OR engineering", "Colombia", "r259200"),
            ("practicante mineria OR petroleo OR oleoducto OR instrumentacion OR metrologia", "Colombia", "r604800"),
            ("practicante transformacion digital OR mejora continua", "Colombia", "r604800"),
        ):
            add_pool(
                scrape_linkedin_slow(q, loc, f_tpr=tpr, max_pages=1, pause_scale=pause_scale),
                f"LI '{q[:28]}' ({loc.split(',')[0]})",
            )

    return list(candidates.values())


def run_strict_sweep(
    sources=ALL_SOURCES,
    dedup_files=None,
    solo_antioquia=False,
    pause_scale=1.0,
    verify_live=True,
):
    """Ejecuta el barrido lento completo y devuelve la lista final filtrada y ordenada."""
    existing_urls, existing_ids = extract_existing_fingerprints(dedup_files)
    if dedup_files:
        print(f"[*] Huellas de deduplicación cargadas: {len(existing_urls)} URLs | {len(existing_ids)} IDs", flush=True)

    config_ramas = bp.load_json(bp.CONFIG_RAMAS_PATH)
    raw_candidates = collect_candidates(sources, existing_urls, existing_ids, pause_scale=pause_scale)
    print(f"\n[*] Candidatas nuevas recolectadas: {len(raw_candidates)}", flush=True)

    pre_filtered = [
        job for job in raw_candidates
        if not bp.title_is_out_of_profile(
            job.get("titulo", ""),
            job.get("descripcion_fuente"),
            company=job.get("empresa", ""),
            url=job.get("url"),
        )
    ]
    print(f"[*] Pasan pre-filtro estricto de perfil: {len(pre_filtered)} (descartadas {len(raw_candidates) - len(pre_filtered)})", flush=True)

    if verify_live:
        verified_open = []
        for idx, job in enumerate(pre_filtered, 1):
            if bp.verify_job_url(job):
                verified_open.append(job)
            if "linkedin.com" in str(job.get("url", "")).lower():
                time.sleep(0.8 * pause_scale)
            if idx % 20 == 0:
                print(f"    Verificadas {idx}/{len(pre_filtered)} (abiertas: {len(verified_open)})...", flush=True)
        print(f"[*] Abiertas verificadas en vivo: {len(verified_open)}", flush=True)
    else:
        verified_open = pre_filtered

    final_jobs = []
    for job in verified_open:
        bp.validate_and_fix_city_coherence(job)
        if not is_in_extended_colombia_geo(job, solo_antioquia=solo_antioquia):
            continue
        c = bp.classify_and_score_job(job, config_ramas)
        if not c:
            continue
        c["tier_geo"] = classify_geo_tier(c)
        final_jobs.append(c)

    final_jobs = bp.deduplicate_across_sources(final_jobs)
    final_jobs.sort(key=lambda x: (x.get("tier_geo", "9"), -x.get("score_pensum", 0)))
    return final_jobs


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Barrido lento estricto de prácticas universitarias técnicas (anti-429, con deduplicación y alertas)."
    )
    parser.add_argument(
        "--dedup-file",
        action="append",
        default=[],
        help="Ruta a un archivo .md o .json previo para excluir URLs/IDs ya vistos (puede repetirse).",
    )
    parser.add_argument(
        "--output-json",
        default=DEFAULT_OUT_JSON,
        help="Ruta de salida JSON (por defecto: vacantes_barrido_estricto.json).",
    )
    parser.add_argument(
        "--output-md",
        default=DEFAULT_OUT_MD,
        help="Ruta de salida del reporte Markdown (por defecto: reporte_barrido_estricto.md).",
    )
    parser.add_argument(
        "--append-md",
        default="",
        help="Opcional: agrega el reporte Markdown al final de un archivo existente.",
    )
    parser.add_argument(
        "--solo-antioquia",
        action="store_true",
        help="Restringir el barrido a Antioquia y Remoto/Híbrido Colombia (excluye presenciales fuera de Antioquia).",
    )
    parser.add_argument(
        "--fuentes",
        default=",".join(ALL_SOURCES),
        help=f"Fuentes separadas por coma. Disponibles: {','.join(ALL_SOURCES)}",
    )
    parser.add_argument(
        "--pausa",
        type=float,
        default=1.0,
        help="Factor multiplicador de pausas anti-429 (por defecto: 1.0).",
    )
    parser.add_argument(
        "--sin-verificar-enlaces",
        action="store_true",
        help="Omite la descarga en vivo de cada oferta (solo modo rápido/prueba).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    print(encabezado_bot("[EXTRA] BARRIDO LENTO ESTRICTO UNIVERSITARIO"))
    sources = tuple(s.strip().lower() for s in args.fuentes.split(",") if s.strip())
    invalid = [s for s in sources if s not in ALL_SOURCES]
    if invalid:
        raise SystemExit(f"Fuentes desconocidas: {', '.join(invalid)}. Usa: {', '.join(ALL_SOURCES)}")

    jobs = run_strict_sweep(
        sources=sources,
        dedup_files=args.dedup_file,
        solo_antioquia=args.solo_antioquia,
        pause_scale=max(0.1, args.pausa),
        verify_live=not args.sin_verificar_enlaces,
    )

    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)

    report_md = render_markdown_report(jobs)
    with open(args.output_md, "w", encoding="utf-8") as f:
        f.write(report_md)

    if args.append_md:
        with open(args.append_md, "a", encoding="utf-8") as f:
            f.write("\n\n---\n\n" + report_md)

    print(f"\n[✓] Barrido estricto completado: {len(jobs)} vacantes nuevas verificadas.")
    for tier_key, label in (("1_ANTIOQUIA", "Antioquia"), ("2_REMOTO_CO", "Remoto/Híbrido CO"), ("3_NACIONAL_TECNICO", "Nacional Técnico")):
        print(f"    {label}: {sum(1 for j in jobs if j.get('tier_geo') == tier_key)}")
    print(f" [✓] JSON: {args.output_json}")
    print(f" [✓] Reporte Markdown: {args.output_md}")


if __name__ == "__main__":
    main()
