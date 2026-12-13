"""
=============================================================================
BOT DE RASTREO DE PRÁCTICAS - INGENIERÍA FÍSICA (UNAL MEDELLÍN) · PORTAL IPF
Autor: Jimmy Stebym Rosero Barrera <jiroserob@unal.edu.co>
Licencia: PolyForm Noncommercial 1.0.0 con descargo de responsabilidad (ver LICENSE)
=============================================================================
Rastrea prácticas en LinkedIn, Magneto365, Computrabajo, ElEmpleo, Pandapé,
Workday, SmartRecruiters, GetOnBoard, Greenhouse, RSS universitarios y búsqueda
web, y las prioriza según el pénsum de Ingeniería Física UNAL.
Alcance: Antioquia con cualquier modalidad; fuera de Antioquia (resto de
Colombia) solo remoto o híbrido.
Salida: vacantes_practicas.json y vacantes_practicas.csv (la página la arma
bot_pagina.py).
"""

import os
import sys
import json
import csv
import re
import time
import threading
import unicodedata
from collections import Counter
from html import unescape
from datetime import datetime
from urllib.parse import quote, unquote, urlparse
import requests
import concurrent.futures

from busqueda_web import buscar_web
from convocatorias_institucionales import FUENTES_PATH, scrape_convocatorias_institucionales
from firma import encabezado_bot, sellar_registros

# Asegurar codificación UTF-8 en terminal de Windows
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"
}

# Antioquia se acepta con cualquier modalidad. "Caldas" solo cuenta junto a
# Antioquia para no confundir el municipio con el departamento de Caldas.
LOCAL_LOCATION_RE = re.compile(
    r"(?<!autopista\s)medell[ií]n|antioquia|valle de aburr[aá]|envigado|itag[uüíi]|\bbello\b|sabaneta|rionegro|"
    r"apartad[oó]|la estrella|copacabana|girardota|caldas,?\s*antioquia|marinilla|barbosa|cisneros|"
    r"el retiro|guarne|santo domingo|puerto berr[ií]o|la ceja|carmen de viboral|el santuario|"
    r"santa fe de antioquia|segovia|remedios|caucasia|yarumal|turbo|carepa|chigorod[oó]|"
    r"salgar|sons[oó]n|amag[aá]|fredonia|jeric[oó]|andes|urrao|zaragoza|el bagre|yond[oó]|"
    r"puerto nare|la uni[oó]n|san pedro de los milagros|donmat[ií]as|entrerr[ií]os|"
    r"santa rosa de osos|san jer[oó]nimo|sopetr[aá]n|buritic[aá]|briceño|ituango",
    re.IGNORECASE,
)
# Fuera de Antioquia (resto de Colombia) solo sirven prácticas
# remotas o híbridas.
REMOTE_MODALITY_RE = re.compile(
    r"\b(?:remot[oa]s?|remote|teletrabajo|trabajo\s+(?:en\s+casa|desde\s+casa)|home[\s-]?office|"
    r"work\s+from\s+home|h[ií]brid[oa]s?|hybrid)\b",
    re.IGNORECASE,
)
REMOTE_ONLY_RE = re.compile(r"\b(?:remot[oa]s?|remote|teletrabajo|work\s+from\s+home)\b", re.IGNORECASE)

CARRERAS_ESPEJO_QUERIES = [
    "practicante ingenieria de control afines",
    "practicante ingenieria electronica afines",
    "practicante ingenieria mecatronica afines",
    "practicante ingenieria electrica afines",
    "practicante ingenieria mecanica afines",
    "practicante ingenieria electromecanica",
    "practicante ingenieria materiales afines",
    "practicante ciencia de datos afines",
    "practicante analitica estadistica matematicas afines",
    "practicante automatizacion control afines",
    "practicante instrumentacion metrologia afines",
    "practicante ingenieria biomedica bioingenieria afines",
    "practicante electromecanica",
    "practicante ciberseguridad",
    "practicante seguridad de la informacion",
    "practicante iot embebidos",
    "practicante hardware firmware",
    "practicante energia solar fotovoltaica",
    "practicante robotica",
    "practicante mantenimiento electromecanico",
    "practicante automatizacion plc",
    "practicante instrumentacion plc scada",
    "practicante control industrial plc",
    "practicante programacion plc tia portal",
    "intern industrial automation plc scada",
    "practicante simulacion modelado cuantitativo afines",
    "practicante ingenieria quimica materiales afines",
    "practicante telecomunicaciones optica afines",
    "practicante matematicas fisica",
    "practicante fisica matematicas estadistica",
    "practicante fisica quimica matematicas",
    "practicante mecanico electronico control",
]

# Búsquedas en todo Colombia: solo se publican si el aviso dice remoto o
# híbrido (se confirma leyendo la descripción completa de cada oferta).
REMOTE_COLOMBIA_QUERIES = [
    "practicante remoto",
    "practicante hibrido",
    "practicante ingenieria remoto",
    "practicante ingenieria hibrido",
    "practicante datos remoto",
    "practicante inteligencia artificial remoto",
    "practicante cloud remoto",
    "practicante rpa remoto",
    "practicante data governance Colombia",
    "practicante ciberseguridad remoto",
    "practicante analitica hibrido",
    "practicante desarrollo python remoto",
    "practicante ingenieria fisica",
    "practicante fisica",
    "practicante actuaria Colombia",
    "practicante riesgos remoto",
    "practicante energia solar Colombia",
    "practicante biomedica Colombia",
    "practicante mineria petroleo Colombia",
    "pasantia remota ingenieria",
    "intern remote Colombia",
    "intern data Colombia",
    "intern software Colombia",
    "intern engineering Colombia",
    "intern cybersecurity Colombia",
    "intern operations Colombia",
    "practicante teletrabajo",
    "practicante automatizacion plc remoto",
]

# Búsquedas web abiertas para encontrar convocatorias fuera de los portales
# que exponen APIs o páginas de resultados fáciles de rastrear.
WEB_SEARCH_QUERIES = [
    ("practicante ingeniería física Medellín", "LOCAL"),
    ("práctica profesional ingeniería carreras afines Medellín", "LOCAL"),
    ("practicante instrumentación automatización metrología Antioquia", "LOCAL"),
    ("practicante electromecánica PLC Medellín", "LOCAL"),
    ("practicante automatización industrial PLC SCADA Antioquia", "LOCAL"),
    ("practicante datos simulación ingeniería Antioquia afines", "LOCAL"),
    ("practicante ciencia de datos IA Python Medellín", "LOCAL"),
    ("practicante ciberseguridad seguridad información Medellín", "LOCAL"),
    ("practicante robótica IoT sistemas embebidos Medellín", "LOCAL"),
    ("practicante confiabilidad mantenimiento ingeniería Antioquia", "LOCAL"),
    ("practicante actuaría riesgos cuantitativos Medellín", "LOCAL"),
    ("practicante propiedad intelectual vigilancia tecnológica Medellín", "LOCAL"),
    ("practicante física médica radioterapia dosimetría Medellín", "LOCAL"),
    ("practicante ingeniería biomédica hospital clínica Medellín", "LOCAL"),
    ("practicante laboratorio materiales ensayos metrología Medellín", "LOCAL"),
    ("practicante energía solar fotovoltaica potencia Medellín", "LOCAL"),
    ("Nutresa aprendices practicantes 2027-1 Colombia", "LOCAL"),
    ("Alkomprar prácticas universitarias 2027-1 Medellín", "LOCAL"),
    ("convocatoria prácticas Distrito Medellín 2027-1", "LOCAL"),
    ("practicante ingeniería física remoto Colombia", "COLOMBIA"),
    ("práctica profesional ingeniería híbrida Colombia afines", "COLOMBIA"),
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_RAMAS_PATH = os.path.join(BASE_DIR, "config_ramas.json")
CONVOCATORIAS_DESTACADAS_PATH = os.path.join(BASE_DIR, "convocatorias_destacadas.json")
OUTPUT_CSV = os.path.join(BASE_DIR, "vacantes_practicas.csv")
OUTPUT_JSON = os.path.join(BASE_DIR, "vacantes_practicas.json")
HISTORIAL_DETECCIONES_PATH = os.path.join(BASE_DIR, "historial_detecciones.json")

SEARCH_QUERIES = list(dict.fromkeys([
    # Tronco común y perfil UNAL Ingeniería Física (todas las variantes posibles)
    "practicante ingenieria fisica",
    "practicante fisica",
    "estudiante ingenieria fisica pasantia",
    "investigador fisico",
    "investigacion fisica",
    "fisico matematico",
    "laboratorio fisica",
    "modelado fisico",
    "intern engineering medellin",
    "data intern medellin",
    "software intern medellin",
    "operations intern medellin",
    "cybersecurity intern medellin",
    "practicante investigacion i+d",
    # Análisis de Datos, IA, RPA, Cloud, Riesgos y Simulaciones
    "practicante datos",
    "practicante analitica",
    "practicante data governance",
    "practicante datos maestros",
    "practicante power bi",
    "practicante rpa",
    "practicante cloud",
    "practicante inteligencia artificial",
    "practicante python",
    "practicante machine learning",
    "practicante simulacion",
    "practicante gemelos digitales",
    "practicante modelado cuantitativo",
    "practicante riesgos datos",
    "practicante ciberseguridad",
    "practicante seguridad de la informacion",
    "practicante desarrollo software python",
    "practicante energia",
    "practicante biomedica",
    "practicante robotica",
    "practicante mineria",
    "practicante petroleo",
    "practicante geofisica",
    "practicante meteorologia",
    "practicante confiabilidad",
    "practicante procesos ingenieria",
    "practicante proyectos ingenieria",
    "practicante actuaria",
    "practicante quant cuantitativo",
    "practicante acustica vibraciones",
    "practicante aeroespacial defensa",
    "practicante propiedad intelectual patentes",
    "practicante vigilancia tecnologica",
    "practicante consultoria tecnologica",
    # Electrónica Digital, Microcontroladores e IoT
    "practicante iot",
    "practicante embebidos",
    "practicante electronica digital",
    "practicante microcontroladores",
    # Electrónica Análoga y Circuitos
    "practicante electronica analoga",
    "practicante circuitos",
    # Instrumentación y Metrología Industrial
    "practicante instrumentacion",
    "practicante metrologia",
    "practicante automatizacion",
    # Diseño Mecánico y Dibujo Técnico
    "practicante diseno mecanico",
    "practicante cad solidworks",
    # Cuántica y Estado Sólido
    "practicante cuantica",
    "practicante semiconductores",
    # Física de Radiaciones y Física Médica
    "practicante radiaciones",
    "practicante fisica medica",
    # Óptica y Visión Artificial
    "practicante optica",
    "practicante optica fotonica",
    "practicante vision artificial",
    # Ciencia de Materiales y Nanotecnología
    "practicante materiales",
    "practicante nanotecnologia",
    # Energía, Potencia y Renovables
    "practicante energia solar",
    "practicante protecciones electricas",
    "practicante potencia transformadores",
    # Mujeres en STEM
    "practicante mujeres stem",
    "programa mujer stem",
    # Convocatorias académicas con distintas etiquetas en Colombia y fuera.
    "practica profesional ingenieria",
    "practica academica ingenieria",
    "estudiante etapa practica ingenieria",
    "pasantia ingenieria",
    "engineering intern Colombia",
    "engineering internship student",
    "engineering co-op student",
    *CARRERAS_ESPEJO_QUERIES,
]))

# Lista negra estricta (texto normalizado sin tildes/minúsculas) en título.
HARD_EXCLUDE_TITLE_TERMS = (
    "administrativ",
    "auxiliar administrativo",
    "adm de empresas",
    "administracion de empresas",
    "logistica",
    "logistico",
    "bodega",
    "almacen",
    "ventas",
    "mercadeo",
    "comercial",
    "cartera",
    "facturas",
    "pagos",
    "cobranza",
    "contable",
    "contabilidad",
    "talento humano",
    "gestion humana",
    "recursos humanos",
    "nomina",
    "recepcion",
    "servicio al cliente",
    "call center",
    "salud",
    "enfermeria",
    "cocina",
    "alimentos y bebidas",
    "mercaderista",
    "lectiva",
    "etapa lectiva",
    "soporte tecnico",
    "soporte ti",
    "soporte y telecomunicaciones",
    "helpdesk",
    "help desk",
    "ensamble",
    "compras y abastecimiento",
    "control interno",
    "control de activos",
    "gestion y control",
    "proteccion de datos",
    "go to market",
    "go-to-market",
    "business operations",
    "fraud operations",
    "prevencion de fraude",
    "operations intern talent pool",
    "sampling",
    "tejeduria",
    "arquitectura",
    "ingenieria civil",
    "civil engineer",
)

HARD_EXCLUDE_TITLE_RE = re.compile(
    r"\b(?:"
    + "|".join(
        re.escape(term).replace(r"\ ", r"\s+") + (r"[a-z]*" if term in ("administrativ",) else r"\b")
        for term in HARD_EXCLUDE_TITLE_TERMS
    )
    + r")",
    re.IGNORECASE,
)

# Trampas en la descripción donde el título parece técnico (ej. "Practicante de IT") pero el cargo real
# es administrativo, almacén de activos, mesa de ayuda, habeas data, auditoría o etapa lectiva.
HARD_EXCLUDE_DESC_RE = re.compile(
    r"\b(?:"
    r"asistente\s+administrativ[oa]|auxiliar\s+administrativ[oa]|"
    r"almacen\s+de\s+activos|bodega\s+de\s+activos|control\s+de\s+almacen|gestion\s+de\s+almacen|"
    r"control\s+de\s+activos\s+y\s+cobros|cartera\s+y\s+cobros|gestion\s+de\s+cobros|control\s+administrativo|"
    r"gestion\s+juridica|proteccion\s+de\s+datos\s+personales|habeas\s+data|"
    r"inventarios\s+y\s+shop\s+display|gestion\s+administrativa\s+de\s+las\s+areas|"
    r"aprendiz\s+de\s+tejeduria|control\s+y\s+la\s+gestion\s+comercial|"
    r"administrativ[oa]\s+en\s+salud|auxiliar\s+de\s+enfermeria|"
    r"procesamiento\s+de\s+facturas|facturacion\s+y\s+cartera|cuentas\s+por\s+(?:pagar|cobrar)|"
    r"etapa\s+lectiva|"
    r"compras\s+y\s+abastecimiento|"
    r"alimentos\s+y\s+bebidas|"
    r"mesa\s+de\s+ayuda|soporte\s+tecnico\s+de\s+primer\s+nivel|"
    r"procesos\s+administrativos\s+del\s+area\s+de\s+produccion|"
    r"en\s+nuestro\s+equipo\s+de\s+ventas|"
    r"mantenimiento\s+de\s+(?:equipos\s+de\s+)?computo|mantenimiento\s+de\s+computadores"
    r")\b",
    re.IGNORECASE,
)

# Trampas ocultas en el slug de la URL (Computrabajo/ElEmpleo suelen recortar "(técnico o tecnólogo)"
# o "administracion-de-empresas" del título HTML, pero lo dejan intacto en el slug de la URL).
HARD_EXCLUDE_URL_SLUG_RE = re.compile(
    r"\b(?:"
    r"administracion\s+de\s+empresas|programas\s+administrativos|auxiliar\s+administrativ[oa]|"
    r"area\s+seguridad|seguridad\s+y\s+salud|etapa\s+lectiva|aprendiz\s+sena|"
    r"soporte\s+tecnico|soporte\s+y\s+telecomunicaciones|logistica|bodega|almacen|ventas|"
    r"gestion\s+humana|talento\s+humano|contabilidad|proteccion\s+de\s+datos|"
    r"control\s+interno|control\s+de\s+activos|arquitectura|ingenieria\s+civil|civil\s+engineer|sampling"
    r")\b",
    re.IGNORECASE,
)
URL_SLUG_TECH_ONLY_RE = re.compile(
    r"\b(?:tecnico\s+o\s+tecnologo|tecnica\s+o\s+tecnologia|solo\s+tecnologo|aprendiz\s+sena|tecnolog[oa])\b",
    re.IGNORECASE,
)

# Señales núcleo de Ingeniería Física / Mantenimiento / Energía / Minería / Instrumentación / Metrología
# que justifican aceptar una vacante PRESENCIAL fuera de Antioquia (en otra ciudad de Colombia).
CORE_NATIONAL_TECH_RE = re.compile(
    r"\b(?:"
    r"fisic[a-z]*|physics|metrolog[a-z]*|instrumentacion|automatizacion|\bplc\b|\bscada\b|"
    r"energia|solar|fotovoltaic[a-z]*|renovable[a-z]*|mineria|petroleo|oleoducto|hidrocarburos|"
    r"mantenimiento|confiabilidad|electromecanic[a-z]*|electric[a-z]*|"
    r"optica|fotonica|cuantic[a-z]*|materiales|semiconductor[a-z]*|radiacion|dosimetria"
    r")\b",
    re.IGNORECASE,
)

# Lista blanca positiva obligatoria (al menos 1 señal fuerte de las 4 áreas técnicas del perfil).
POSITIVE_TECH_WHITELIST_RE = re.compile(
    r"\b(?:"
    r"ingenier[a-z]*|engineering|engineer|"
    r"fisic[a-z]*|physics|"
    r"datos|data|analitic[a-z]*|analisis\s+de\s+datos|\bbi\b|power\s*bi|business\s+intelligence|"
    r"python|\bsql\b|\betl\b|"
    r"automatiz[a-z]*|automation|\bplc\b|\bscada\b|\brpa\b|"
    r"\bia\b|\bai\b|genai|inteligencia\s+artificial|machine\s+learning|"
    r"software|developer|desarroll[a-z]*|"
    r"mantenimiento|confiabilidad|mejora\s+continua|transformacion\s+digital|"
    r"energia|solar|fotovoltaic[a-z]*|renovable[a-z]*|"
    r"electromecanic[a-z]*|electric[a-z]*|electronic[a-z]*|mecatronic[a-z]*|mecanic[a-z]*|"
    r"instrumentacion|metrologia|control\s+(?:de\s+procesos|automatico|industrial|electrico|electronico)|procesos|i\+d|r&d|"
    r"laboratorio\s+de\s+(?:ensayos|metrologia|calibracion|fisica|materiales|electronica|investigacion)|"
    r"mineria|petroleo|hidrocarburos|ciberseguridad|cybersecurity|cloud|iot|embebid[a-z]*|firmware|"
    r"optica|materiales|biomedic[a-z]*|actuaria|simulacion|cuantic[a-z]*|semiconductor[a-z]*"
    r")\b",
    re.IGNORECASE,
)

# Señales académicas explícitas de nivel universitario/profesional (texto normalizado).
# Evita falsos positivos con frases genéricas de RRHH ("tu futuro profesional", "crecimiento profesional", "experiencia profesional").
UNIVERSITY_LEVEL_STRICT_RE = re.compile(
    r"\b(?:"
    r"universitari[oa]s?|pregrado|practicante\s+universitari[oa]|practicante\s+profesional|"
    r"practica\s+profesional|practica\s+universitaria|practica\s+academica|"
    r"carrera\s+profesional\s+(?:en|de)|programas?\s+profesional(?:es)?|"
    r"estudiantes?\s+profesional(?:es)?|estudiantes?\s+(?:activos?\s+)?de\s+ingenier[a-z]*|"
    r"ultimos?\s+semestres?\s+de\s+(?:ingenier|fisic|matemat|estadist|ciencia|datos|pregrado)|"
    r"ingenieria\b|engineering\b|undergraduate|bachelor|university\s+student|graduate\s+program|"
    r"intern(?:ship)?s?|co[\s-]?op|"
    r"tecnic[oa]s?,?\s+tecnolog[oa]s?\s+o\s+(?:profesional(?:es)?|universitari[oa]s?|pregrado)|"
    r"tecnica,?\s+tecnologica\s+o\s+(?:profesional|pregrado|universitaria)|hasta\s+profesional"
    r")\b",
    re.IGNORECASE,
)

# Exclusión de cargos Senior / Principal / Lead o con experiencia laboral (>= 2 años).
SENIOR_TITLE_RE = re.compile(
    r"\b(?:senior|sr\.?|principal|lead|staff|architect|arquitecto|gerente|director|jefe|"
    r"coordinador|especialista|lider|manager|head\s+of|vp)\b",
    re.IGNORECASE,
)
EXPERIENCE_YEARS_RE = re.compile(
    r"(?:"
    r"(?:\+\s*[2-9]|[2-9]\s*\+|mas\s+de\s+[1-9]|minimo\s+(?:de\s+)?[2-9]|al\s+menos\s+[2-9]|[2-9]\s*(?:a|-)\s*\d+)\s*"
    r"anos?(?:\s+de\s+experiencia)?(?!\s+(?:en\s+el\s+mercado|de\s+trayectoria|de\s+historia|liderando|creando|construyendo|operando|fundada|siendo))|"
    r"experiencia\s+(?:laboral\s+|profesional\s+|comprobable\s+|previa\s+)?(?:minima\s+)?(?:de\s+)?(?:\+\s*)?[2-9]\+?\s*anos?|"
    r"(?:\+\s*[2-9]|[2-9]\s*\+|at\s+least\s+[2-9]|minimum\s+(?:of\s+)?[2-9]|[2-9]\s*(?:to|-)\s*\d+)\s*"
    r"years?(?:\s+of)?\s+(?:relevant\s+|work\s+|professional\s+|hands[\s-]?on\s+)?experience"
    r")\b",
    re.IGNORECASE,
)

# Alertas de requisitos por encima del perfil B1 / sin certificaciones pagas.
HIGH_ENGLISH_ALERT_RE = re.compile(
    r"\b(?:"
    r"ingles\s+(?:nivel\s+)?(?:b2\+|c1|c2|avanzado|fluido|conversacional|bilingue)|"
    r"ingles\s+(?:nivel\s+)?b2\s*(?:\+|o\s+superior|en\s+adelante|conversacional|obligatorio|indispensable|requerido)|"
    r"nivel\s+(?:de\s+)?ingles\s*[:\-]?\s*(?:b2\+|b2\s+conversacional|b2\s+obligatorio|c1|c2|avanzado|fluido|bilingue)|"
    r"(?:b2\+|c1|c2|fluent|advanced|proficient|conversational)\s+(?:english|ingles)|"
    r"english\s*(?:level\s*[:\-]?\s*)?(?:b2\+|c1|c2|fluent|advanced|conversational)|"
    r"bilingue\s+(?:obligatorio|indispensable|excluyente|requerido)"
    r")\b",
    re.IGNORECASE,
)
PAID_CERT_ALERT_RE = re.compile(
    r"\b("
    r"az[\s-]?900|dp[\s-]?900|ai[\s-]?900|az[\s-]?104|az[\s-]?204|"
    r"finops(?:\s+certified|\s+practitioner)?|"
    r"aws\s+certified(?:\s+[a-z\s]+)?|"
    r"google\s+cloud\s+certified|gcp\s+certified|"
    r"ccna|ccnp|pmp|cissp|comptia|itil\s+v?[34]|"
    r"six\s+sigma\s+(?:green|black)\s+belt|"
    r"certified\s+kubernetes|cka\b|ckad\b|scrum\s+master\s+certificad[oa]"
    r")\b",
    re.IGNORECASE,
)

# Ciudades colombianas fuera de Antioquia para validar coherencia URL / descripción vs ubicación.
NON_ANTIOQUIA_CO_CITIES = (
    ("bogota", "Bogotá, D.C."),
    ("cali", "Cali, Valle del Cauca"),
    ("barranquilla", "Barranquilla, Atlántico"),
    ("cartagena", "Cartagena, Bolívar"),
    ("bucaramanga", "Bucaramanga, Santander"),
    ("pereira", "Pereira, Risaralda"),
    ("manizales", "Manizales, Caldas"),
    ("armenia", "Armenia, Quindío"),
    ("ibague", "Ibagué, Tolima"),
    ("cucuta", "Cúcuta, Norte de Santander"),
    ("neiva", "Neiva, Huila"),
    ("santa marta", "Santa Marta, Magdalena"),
    ("villavicencio", "Villavicencio, Meta"),
    ("pasto", "Pasto, Nariño"),
    ("monteria", "Montería, Córdoba"),
    ("valledupar", "Valledupar, Cesar"),
    ("popayan", "Popayán, Cauca"),
    ("tunja", "Tunja, Boyacá"),
    ("yopal", "Yopal, Casanare"),
    ("barrancabermeja", "Barrancabermeja, Santander"),
    ("chia", "Chía, Cundinamarca"),
    ("soacha", "Soacha, Cundinamarca"),
    ("cota", "Cota, Cundinamarca"),
    ("tenjo", "Tenjo, Cundinamarca"),
    ("tocancipa", "Tocancipá, Cundinamarca"),
    ("yumbo", "Yumbo, Valle del Cauca"),
    ("palmira", "Palmira, Valle del Cauca"),
)
NON_COLOMBIA_LOCATION_RE = re.compile(
    r"\b(?:mexico|ciudad\s+de\s+mexico|cdmx|guadalajara|monterrey|argentina|buenos\s+aires|"
    r"chile|santiago\s+de\s+chile|peru|lima|espana|madrid,\s*espana|barcelona|"
    r"united\s+states|estados\s+unidos|\busa\b|brasil|brazil|sao\s+paulo|ecuador|quito|guayaquil|"
    r"panama|costa\s+rica|uruguay|montevideo|guatemala|bolivia|paraguay|venezuela)\b",
    re.IGNORECASE,
)

EXCLUDED_ROLES = [
    r"\brecepcionista\b",
    r"\benfermer[ao]\b",
    r"\brecursos\s+humanos\b",
    r"\btalento\s+humano\b",
    r"\bpsicolog[ao]\b",
    r"\blibranza\b",
    r"\bturismo\b",
    r"\babogad[ao]\b",
    r"\bderecho\b",
    r"\bcontabilidad\b",
    r"\bcontable\b",
    r"\boperario\s+(?:de\s+)?empaque\b",
    r"\bcajer[ao]\b",
    r"\bcocina\b",
    r"\bmeser[ao]\b",
    r"\basesor[a]?\s+comercial\b",
    r"\bejecutiv[ao]\s+comercial\b",
    r"\bvendedor[a]?\b",
    r"\bcall\s+center\b",
    r"\bcobranza\b",
    r"\btrabajo\s+social\b",
    r"\bmec[aá]nic[oa]\s+automotriz\b",
    r"\bcompras\b",
    r"\bdesarrollo\s+comercial\b",
    r"\b(?:aprendiz|practicante|auxiliar)\s+administrativ[oa]s?\b",
    r"\bcultura\s+y\s+desarrollo\b",
]

TERMINOS_MUJERES_RE = re.compile(r'\b(mujer|mujeres|women|women in tech|femenin[ao]?|stem)\b', re.IGNORECASE)
CONVOCATORIA_MUJERES_RE = re.compile(
    r"\b(?:solo|exclusiv[oa]mente|dirigid[oa]s?\s+(?:a|para)|women\s+only|for\s+women)\b.{0,60}\b(?:mujeres|women|femenin[ao]?)\b|"
    r"\b(?:mujeres|women|femenin[ao]?)\b.{0,60}\b(?:solo|exclusiv[oa]mente|only)\b",
    re.IGNORECASE,
)
PRACTICE_RE = re.compile(
    r"\b(?:practicantes?|pr[aá]ctica(?:s)?(?:\s+(?:profesional(?:es)?|acad[eé]mica(?:s)?|universitaria(?:s)?|formativa(?:s)?))?|"
    r"estudiante\s+en\s+(?:etapa\s+)?pr[aá]ctica|etapa\s+productiva|pasant[ií]a(?:s)?|"
    r"intern(?:ship)?s?|trainee|co[\s-]?op|industrial\s+placement|aprendiz|aprendices|estudiantes?\s+(?:de|en|universitari[oa]s?)\b)\b",
    re.IGNORECASE,
)
# Carreras o áreas que no corresponden a un ingeniero físico cuando el título
# las nombra sin mencionar ninguna carrera afín.
CARRERA_NO_AFIN_RE = re.compile(
    r"\b(?:administrativ|administraci[oó]n\s+de\s+empresas|adm\s+empresas|psicolog|contab|contadur|mercade|marketing|trade\b|"
    r"dise[ñn]o\s+(?:gr[aá]fico|visual|audiovisual|industrial|de\s+modas|textil|editorial)|audiovisual|"
    r"comunicaci[oó]n|periodis|deport|archivo|documental|compensaci[oó]n|vigilan|escolta|jur[ií]dic|derecho|recepci[oó]n|reservas|gesti[oó]n\s+documental|"
    r"contrataci[oó]n|servicio\s+al\s+cliente|cumplimiento|comercial|ventas|selecci[oó]n|n[oó]mina|"
    r"cocina|barismo|hotel|negocios\s+internacionales|comercio\s+(?:exterior|internacional)|aduanas|auditor|tributari|cr[eé]dito|seguros|bienestar|sst\b|"
    r"seguridad\s+y\s+salud|salud\s+ocupacional|seguridad\s+vial|talento|gesti[oó]n\s+humana|"
    r"desarrollo\s+(?:social|humano|organizacional|comunitario|empresarial|del?\s+talento)|"
    r"corporativ|eventos|m[eé]dic[oa]s?\s+(?:general|especialista)|visitador|qu[ií]mic[oa]\s+farmac[eé]utic[oa]|regencia|farmacia|"
    r"criminal[ií]stica|forense|geolog[ií]a|ge[oó]log[oa]|investigaciones\s+econ[oó]micas|cartera|tesorer[ií]a|facturaci[oó]n|"
    r"calceter[ií]a|confecci[oó]n|empaques?\b|bodega|almac[eé]n|inventarios?\b|gesti[oó]n\s+integral\s+del\s+transporte|"
    r"aires\s+acondicionados|mantenimiento\s+de\s+(?:equipos\s+de\s+)?c[oó]mputo|mantenimiento\s+de\s+computadores|soporte\s+t[eé]cnico|mesa\s+de\s+ayuda|help\s*desk|"
    r"sales|business\s+development|finance|accounting|legal\b|human\s+resources|\bhr\b|recruit|talent|"
    r"communications|customer|fraud|disputes|risk\b|conservation|events?\b|social\s+media|content\b|"
    r"partnerships|real\s+estate)",
    re.IGNORECASE,
)
CARRERA_AFIN_RE = re.compile(
    r"\b(?:f[ií]sic|electr[oó]nic|el[eé]ctric|electricidad|mecatr[oó]nic|mec[aá]nic|electromec[aá]nic|automatizaci|"
    r"instrumentaci|control\s+(?:autom|de\s+procesos|industrial|el[eé]ctric|electr[oó]nic)|ingenier[ií]a\s+de\s+control|materiales|metal[uú]rg|metrolog|datos|data\b|anal[ií]tic|estad[ií]stic|matem[aá]tic|"
    r"biom[eé]dic|bioingenier|telecomunicaci|energ[ií]a|renovable|solar|fotovoltaic|"
    r"ciencias(?!\s+(?:agropecuarias|forenses|sociales|pol[ií]ticas|de\s+la\s+salud|econ[oó]micas|del\s+deporte|de\s+la\s+educaci[oó]n))|stem\b|"
    r"todas\s+las\s+ingenier[ií]as|cualquier\s+ingenier[ií]a|python|\bsql\b|\betl\b|\bbi\b|power\s*bi|programaci|software|sotfware|"
    r"desarroll(?:o(?!\s+(?:social|humano|organizacional|comunitario|empresarial|de\s+mercados|para\s+el\s+talento|del?\s+talento|de\s+medios))|ador)|"
    r"sistemas(?!\s+integrados?\s+de\s+gesti[oó]n|\s+de\s+gesti[oó]n)|inform[aá]tica|ciberseguridad|ciberseguirdad|seguridad\s+de\s+la\s+informaci[oó]n|\bti\b|\bit\b|"
    r"tecnolog[ií]as?\s+de\s+(?:la\s+)?informaci[oó]n|digital\s+tecnolog[ií]a|transformaci[oó]n\s+digital|"
    r"inteligencia\s+artificial|machine\s+learning|genai|\bia\b|\bai\b|\bplc\b|\bscada\b|iot\b|embebid|firmware|rob[oó]tic|[oó]ptic|"
    r"l[aá]ser|ingenier[ií]a\s+qu[ií]mica|fisicoqu[ií]mica|nanotecnolog|simulaci|investigaci[oó]n(?!\s+de\s+mercados)|i\+d|"
    r"innovaci[oó]n\s+(?:tecnol[oó]g|cient[ií]fic|industrial|digital)|"
    r"laboratorio\s+(?:de\s+)?(?:f[ií]sic|materiales|ensayos|metrolog|calibraci|electr[oó]nic|qu[ií]mic|investigaci)|"
    r"mantenimiento\s+(?:el[eé]ctric|electromec[aá]nic|industrial|predictiv|biom[eé]dic|de\s+planta)|"
    r"ac[uú]stic|vibraciones|ultrasonido|ensayos\s+no\s+destructivos|aeroespacial|aeron[aá]utic|aerodin[aá]mic|radar|lidar|drones|sat[eé]lit|defensa|"
    r"actuar[ií]a|cuantitativ|quant\b|estoc[aá]stic|econof[ií]sic|riesgo\s+(?:financiero|cuantitativo|de\s+mercado|de\s+cr[eé]dito|tecnol[oó]gico|cibern[eé]tico)|"
    r"consultor[ií]a\s+tecnol[oó]g|propiedad\s+intelectual|patentes|vigilancia\s+tecnol[oó]g|prototipos|multif[ií]sic|comsol|ansys|openfoam|\bhpc\b|"
    r"data\s+governance|gobierno\s+de\s+datos|datos\s+maestros|\brpa\b|apps\s+script|\bapis?\b|pcba|gemelo\s+digital|digital\s+twin|"
    r"geof[ií]sic|sismolog|meteorolog|oceanograf|hidrolog|emc\b|emi\b|compatibilidad\s+electromagn|tribolog|confiabilidad|an[aá]lisis\s+de\s+fallas|"
    r"biomec[aá]nic|neuroingenier|reolog|iluminaci[oó]n|colorimetr|operations\s+(?:student\s+)?intern|miner[ií]a|petr[oó]leo|hidrocarburos|"
    r"engineer|physics|scien(?!ces?\s+(?:forensic|social))|developer|software\s+development|cloud|devops|infraestructura|infrastructure|hardware|research|electrical|mechanical|"
    r"r&d|automation|robotics|optics|photonics|semiconductor|quantum|cu[aá]ntic|radiation|cybersecurity)",
    re.IGNORECASE,
)
# Áreas técnicas genéricas: no rescatan un título de otra carrera ni un aviso SENA,
# pero sí permiten conservar vacantes universitarias de ingeniería, procesos, proyectos,
# producción, calidad industrial, mejora continua, transformación digital o mantenimiento de planta.
AREA_TECNICA_RE = re.compile(
    r"\b(?:ingenier[ií]a|ingenier[oa]s?|procesos|proyectos|producci[oó]n|mantenimiento|confiabilidad|planta|manufactura|mejora\s+continua|transformaci[oó]n\s+digital|calidad)\b",
    re.IGNORECASE,
)

# Títulos que pertenecen inequívocamente a áreas no afines a Ingeniería Física
# (salvo cuando el cargo es explícitamente de Analítica/Ciencia de Datos/BI o Ingeniería).
TITULO_AJENO_ESTRICTO_RE = re.compile(
    r"\b(?:marketing|mercadeo|gesti[oó]n\s+documental|archiv[oí]|sst\b|seguridad\s+y\s+salud\s+en\s+el\s+trabajo|salud\s+ocupacional|"
    r"sistemas?\s+integrados?\s+de\s+gesti[oó]n|primera\s+infancia|contabilidad|contadur[ií]a|derecho|jur[ií]dic|"
    r"psicolog[ií]a|hoteler[ií]a|turismo|cocina|gastronom[ií]a|enfermer[ií]a|odontolog[ií]a|veterinari|zootecn|"
    r"dise[nñ]o\s+de\s+modas|dise[nñ]o\s+gr[aá]fico|licenciatura|lenguas|deportes|actividad\s+f[ií]sica|deportiva|"
    r"comunicaci[oó]n\s+social|periodismo|publicidad|mercaderista|almac[eé]n|bodega|talent\s+acquisition|recruiter|reclutamiento)\b",
    re.IGNORECASE,
)
TITULO_DATOS_O_ING_RE = re.compile(
    r"\b(?:anal[ií]tica\s+de\s+datos|ciencia\s+de\s+datos|data\s+bi|business\s+intelligence|data\s+scien|machine\s+learning|ingenier[ií]a\s+(?:f[ií]sica|electr[oó]nica|el[eé]ctrica|mecatr[oó]nica|mec[aá]nica|electromec[aá]nica|de\s+sistemas|de\s+control|de\s+materiales|biom[eé]dica|de\s+software|de\s+telecomunicaciones))\b",
    re.IGNORECASE,
)

# Avisos exclusivos para nivel técnico o tecnólogo (SENA) que no incluyen nivel profesional/universitario ni ingeniería.
SOLO_TECNICO_TECNOLOGO_RE = re.compile(
    r"\b(?:aprendiz\s+sena|cuota\s+sena|aprendiz\s+tecnic[oa]|aprendices?\s+tecnic[oa]s?|tecnic[oa]s?\s+laboral(?:es)?|"
    r"solo\s+tecnolog[oa]s?|solo\s+tecnic[oa]s?|exclusivamente\s+tecnolog[oa]s?|exclusivo\s+sena|"
    r"preferiblemente\s+tecnolog[oa](?:\s*\(\s*a\s*\))?|tecnolog[oa]\s*\(\s*a\s*\)|"
    r"tecnic[oa]s?\s+o\s+tecnolog[oa]s?|tecnic[oa]s?\s*/\s*tecnolog[oa]s?|"
    r"(?:una?\s+)?tecnica\s+o\s+tecnologia|tecnicas?\s+o\s+tecnologias?|tecnologia\s+en|"
    r"(?:estudios?|programas?|formacion)\s+tecnic[oa]s?\s+o\s+tecnologic[oa]s?|"
    r"estudiantes?\s+(?:de\s+)?(?:una?\s+)?tecnic[oa]s?|estudiantes?\s+(?:de\s+)?(?:una?\s+)?tecnologia|"
    r"etapa\s+lectiva\s+y\s+productiva|etapa\s+lectiva\b|"
    r"media\s*\(\s*10|structural\s+student\s*\(\s*sena\s*\)|"
    r"nivel\s+de\s+estudio\s*:?\s*tecnic[oa]s?\b|"
    r"nivel\s+de\s+educacion:\s*tecnic|nivel\s+de\s+educacion:\s*tecnolog[oa](?!\s+hasta\s+profesional))\b",
    re.IGNORECASE,
)
SOLO_TECNICO_TITULO_RE = re.compile(
    r"\b(?:sena|aprendiz\s+sena|tecnic[oa]s?|tecnolog[oa]s?|solo\s+tecnolog[oa]s?|tecnic[oa]s?\s+o\s+tecnolog[oa]s?|tecnica\s+o\s+tecnologia|tecnologia\s+en|etapa\s+lectiva|lectiva)\b|media\s*\(\s*10",
    re.IGNORECASE,
)
# Marcadores SENA/lectiva inapelables en título (nunca rescatables aunque el cuerpo nombre ingeniería).
SENA_HARD_TITLE_RE = re.compile(
    r"\(\s*sena\s*\)|\b(?:aprendiz\s+sena|solo\s+tecnolog[oa]s?|solo\s+tecnic[oa]s?|etapa\s+lectiva|lectiva)\b|media\s*\(\s*10",
    re.IGNORECASE,
)
# Marcadores inapelables en descripción (nunca rescatables como práctica profesional universitaria).
SENA_HARD_DESC_RE = re.compile(
    r"\b(?:solo\s+tecnolog[oa]s?|solo\s+tecnic[oa]s?|exclusivamente\s+tecnolog[oa]s?|exclusivo\s+sena|etapa\s+lectiva)\b|media\s*\(\s*10",
    re.IGNORECASE,
)
# No usar bare "universidad" porque Computrabajo imprime "Educación mínima: Universidad / Carrera técnica"
# incluso en ofertas 100% técnicas/SENA.
COMPUTRABAJO_BOILERPLATE_RE = re.compile(
    r"Requerimientos\s+Educaci[oó]n\s+m[ií]nima:\s*Universidad\s*/\s*Carrera\s+t[eé]cn(?:ica|ol[oó]gica)",
    re.IGNORECASE,
)
NIVEL_UNIVERSITARIO_RE = re.compile(
    r"\b(?:universitari[oa]s?|pregrado|(?<!tu\s)(?<!su\s)carrera\s+profesional|"
    r"formaci[oó]n\s+profesional(?!\s+en\s+(?:una?|el|la|nuestra)\s+(?:multinacional|empresa|compa[nñ][ií]a|organizaci[oó]n))|"
    r"programas?\s+profesional(?:es)?|estudiantes?\s+profesional(?:es)?|practicantes?\s+profesional(?:es)?|"
    r"profesionales?,?\s+t[eé]cnicos|t[eé]cnic[oa]s?,?\s+tecn[oó]log[oa]s?\s+o\s+(?:profesional(?:es)?|universitari[oa]s?|pregrado)|"
    r"t[eé]cnica,?\s+tecnol[oó]gica\s+o\s+(?:profesional|pregrado|universitaria)|hasta\s+profesional|"
    r"estudiantes?\s+(?:activos?\s+)?de\s+ingenier[ií]a|[uú]ltimos?\s+semestres?\s+de\s+ingenier|"
    r"undergraduate|bachelor|graduate\s+program|university\s+student)\b",
    re.IGNORECASE,
)
HOTEL_COMPANY_RE = re.compile(r"\b(?:hotel|hotels|hoteles|hostal|resort)\b", re.IGNORECASE)

# Rescate académico estricto para ofertas que mencionan SENA / técnica / tecnología en descripción:
# exige mención inequívoca de pregrado / universitario (NO frases de RRHH como "tu futuro profesional" o "crecimiento profesional").
UNIV_ACADEMIC_RESCUE_RE = re.compile(
    r"\b(?:"
    r"universitari[oa]s?|pregrado|practicante\s+profesional|estudiantes?\s+profesional(?:es)?|"
    r"carrera\s+profesional\s+(?:en|de)|programas?\s+profesional(?:es)?|"
    r"estudiantes?\s+(?:activos?\s+)?de\s+ingenier[a-z]*|ultimos?\s+semestres?\s+de\s+ingenier|"
    r"(?:tecnic[oa]s?,?\s*)?tecnolog[oa]s?\s+o\s+(?:profesional(?:es)?|universitari[oa]s?|pregrado)|"
    r"(?:tecnica,?\s*)?tecnologica\s+o\s+(?:profesional|pregrado|universitaria)|"
    r"sea\s+de\s+carrera\s+profesional|hasta\s+profesional|undergraduate|bachelor"
    r")\b",
    re.IGNORECASE,
)

def is_sena_or_tech_only(title, descripcion=None, url=None):
    """True si el aviso es exclusivo para aprendices SENA / técnicos / tecnólogos sin pregrado universitario en ingeniería/datos."""
    title_txt = str(title or "")
    title_norm = normalize_match_text(title_txt)
    if SENA_HARD_TITLE_RE.search(title_norm):
        return True
    has_univ_in_title = bool(re.search(r"\b(?:universitari[oa]s?|profesional(?:es)?|pregrado)\b", title_norm))
    has_tech_in_title = bool(POSITIVE_TECH_WHITELIST_RE.search(title_norm))
    if SOLO_TECNICO_TITULO_RE.search(title_norm):
        # En título, solo se rescata si explícitamente menciona universitario/profesional en ingeniería/datos
        if not (has_univ_in_title and has_tech_in_title):
            return True
    url_slug_norm = normalize_match_text(urlparse(str(url or "")).path).replace("-", " ").replace("_", " ") if url else ""
    url_has_tech_only = bool(url_slug_norm and URL_SLUG_TECH_ONLY_RE.search(url_slug_norm))
    if url_has_tech_only and not descripcion:
        return True
    if not descripcion:
        return False
    desc_clean = COMPUTRABAJO_BOILERPLATE_RE.sub(" ", str(descripcion))
    desc_norm = normalize_match_text(desc_clean)
    if SENA_HARD_DESC_RE.search(desc_norm):
        return True
    combined_norm = f"{title_norm} {desc_norm}"
    has_univ_explicit = bool(UNIV_ACADEMIC_RESCUE_RE.search(combined_norm))
    has_eng_or_data = bool(POSITIVE_TECH_WHITELIST_RE.search(combined_norm))
    can_rescue = has_univ_explicit and has_eng_or_data
    if url_has_tech_only and not can_rescue:
        return True
    if re.search(r"educacion\s+minima:\s*(?:bachillerato|educacion\s+basica|educacion\s+media)", desc_norm) and not can_rescue:
        return True
    if SOLO_TECNICO_TECNOLOGO_RE.search(desc_norm) and not can_rescue:
        return True
    if re.search(r"\bsena\b", desc_norm) and not can_rescue:
        return True
    return False

def is_senior_or_experienced_role(title, descripcion=None):
    """True si el aviso corresponde a un cargo Senior/Principal/Lead o exige experiencia laboral (>= 2 años)."""
    title_norm = normalize_match_text(title)
    if SENIOR_TITLE_RE.search(title_norm):
        return True
    if EXPERIENCE_YEARS_RE.search(title_norm):
        return True
    if descripcion:
        desc_norm = normalize_match_text(descripcion)
        if EXPERIENCE_YEARS_RE.search(desc_norm):
            return True
    return False

def has_university_and_technical_whitelist(title, descripcion=None, perfil=None, resumen=None, tipo_empleo=None):
    """Lista blanca positiva obligatoria:
    1) Nivel universitario/profesional (o intern / practicante técnico sin señales SENA), Y
    2) Al menos una señal fuerte en las 4 áreas técnicas del perfil.
    """
    title_norm = normalize_match_text(title)
    desc_clean = COMPUTRABAJO_BOILERPLATE_RE.sub(" ", str(descripcion or ""))
    full_norm = normalize_match_text(f"{title or ''} {perfil or ''} {resumen or ''} {desc_clean} {tipo_empleo or ''}")
    # Eliminar menciones no científicas de "física" antes de evaluar la lista blanca.
    full_clean_phys = normalize_match_text(FISICA_FALSA_RE.sub(" ", f"{title or ''} {perfil or ''} {resumen or ''} {desc_clean}"))
    if not POSITIVE_TECH_WHITELIST_RE.search(full_clean_phys):
        return False
    # Si el título empieza por "Aprendiz" sin mencionar universitario/ingeniería, exigir prueba académica
    # explícita de nivel universitario/pregrado en la descripción (evita aprendices técnicos/SENA genéricos).
    if re.match(r"^\s*aprendiz\b", title_norm) and not re.search(r"\b(?:universitari[oa]|ingenier[a-z]*)\b", title_norm):
        if not UNIV_ACADEMIC_RESCUE_RE.search(full_norm):
            return False
    # Títulos genéricos de una sola palabra ("Practicante", "Intern") requieren carrera técnica explícita en el texto.
    if title_is_generic_program(str(title or "")):
        if not CARRERA_AFIN_EXPLICITA_RE.search(f"{perfil or ''} {resumen or ''} {desc_clean}") and not re.search(
            r"\b(?:ciencia\s+de\s+datos|desarrollo\s+de\s+software|ingenier[ií]a\s+(?:de\s+sistemas|electr[oó]nica|el[eé]ctrica|mec[aá]nica|mecatr[oó]nica|f[ií]sica|de\s+control))\b",
            f"{perfil or ''} {resumen or ''} {desc_clean}",
            re.IGNORECASE,
        ):
            return False
    if UNIVERSITY_LEVEL_STRICT_RE.search(full_norm):
        return True
    # Títulos universitarios estándar ("Practicante Análisis de Datos", "Practicante Transformación Digital")
    # que usan "practicante" (no "aprendiz") con señal técnica fuerte y sin marcas SENA/técnico.
    if re.search(r"\bpracticantes?\b", full_norm) and not re.search(r"\b(?:aprendiz|sena|tecnic[oa]|tecnolog[oa]|auxiliar)\b", full_norm):
        return True
    return False

def detect_requirement_alerts(title, descripcion=None):
    """Detecta alertas por inglés conversacional B2+/C1 obligatorio o certificaciones pagas obligatorias."""
    text_norm = normalize_match_text(f"{title or ''} {descripcion or ''}")
    alerta_ingles = bool(HIGH_ENGLISH_ALERT_RE.search(text_norm))
    certs_found = []
    for match in PAID_CERT_ALERT_RE.finditer(text_norm):
        cert = re.sub(r"\s+", " ", match.group(1)).strip().upper()
        if cert not in certs_found:
            certs_found.append(cert)
    alerta_certs = bool(certs_found)
    alertas = []
    if alerta_ingles:
        alertas.append("Exige inglés B2+/C1 conversacional (tu nivel real: B1 lectura técnica)")
    if alerta_certs:
        alertas.append(f"Menciona certificación paga ({', '.join(certs_found)})")
    return {
        "alerta_ingles_alto": alerta_ingles,
        "alerta_certificacion_paga": alerta_certs,
        "certificaciones_detectadas": certs_found,
        "alertas_requisitos": alertas,
    }

def is_publication_stale(fecha_publicacion, today=None, max_days=None):
    """True si la fecha de publicación (ISO o texto relativo/mes en español) supera max_days."""
    if max_days is None:
        max_days = MAX_DIAS_PUBLICACION
    today = today or datetime.now().date()
    raw = str(fecha_publicacion or "").strip()
    if not raw:
        return False
    if re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        try:
            pub_date = datetime.fromisoformat(raw[:10]).date()
            return (today - pub_date).days > max_days
        except ValueError:
            return False
    norm = normalize_match_text(raw)
    m_days = re.search(r"hace\s+(?:mas\s+de\s+)?(\d+)\s+dias?", norm)
    if m_days:
        return int(m_days.group(1)) > max_days
    m_weeks = re.search(r"hace\s+(?:mas\s+de\s+)?(\d+)\s+semanas?", norm)
    if m_weeks:
        return int(m_weeks.group(1)) * 7 > max_days
    if re.search(r"hace\s+(?:mas\s+de\s+)?(?:un|1|[2-9]|\d+)\s+mes(?:es)?|\b(?:1|[2-9])\s+months?\s+ago\b", norm):
        return True
    m_en_days = re.search(r"\b(\d+)\s+days?\s+ago\b", norm)
    if m_en_days:
        return int(m_en_days.group(1)) > max_days
    meses_es = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
        "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
        "noviembre": 11, "diciembre": 12,
    }
    m_mes = re.search(r"\b(?:(\d{1,2})\s+de\s+)?(" + "|".join(meses_es) + r")(?:\s+(?:de|del)\s+(\d{4}))?\b", norm)
    if m_mes:
        day_num = int(m_mes.group(1)) if m_mes.group(1) else 28
        month_num = meses_es[m_mes.group(2)]
        year_num = int(m_mes.group(3)) if m_mes.group(3) else today.year
        if not m_mes.group(3) and month_num > today.month:
            year_num -= 1
        try:
            pub_date = datetime(year_num, month_num, min(day_num, 28)).date()
            return (today - pub_date).days > max_days
        except ValueError:
            return False
    return False

def validate_and_fix_city_coherence(job):
    """Verifica coherencia entre la ciudad reportada, el slug de la URL y la descripción.

    Ejemplo: evita marcar como 'Medellín' una URL de ElEmpleo cuyo slug dice 'bogota'
    o una descripción que declara explícitamente 'Ubicación: Bogotá'.
    """
    if not isinstance(job, dict):
        return job
    ubicacion = str(job.get("ubicacion") or "")
    url_path_norm = normalize_match_text(urlparse(str(job.get("url") or "")).path).replace("-", " ").replace("_", " ")
    desc_norm = normalize_match_text(f"{job.get('resumen_fuente', '')} {job.get('descripcion_fuente', '')}")
    url_has_antioquia = bool(LOCAL_LOCATION_RE.search(url_path_norm))

    detected_city = None
    # 1. Prioridad máxima: ciudad explícita en el slug de la URL (ej. ElEmpleo /aprendiz-desarrollo-bogota-1886793989)
    if not url_has_antioquia and url_path_norm:
        for slug_city, label in NON_ANTIOQUIA_CO_CITIES:
            if re.search(r"\b" + re.escape(slug_city) + r"\b", url_path_norm):
                detected_city = label
                break

    # 2. Segunda verificación: línea explícita de ubicación/ciudad/sede en la descripción.
    if not detected_city and desc_norm:
        for loc_match in re.finditer(r"\b(?:ubicacion|ciudad|sede|lugar\s+de\s+trabajo|location)\s*[:\-]\s*([^\n.;|]{2,70})", desc_norm):
            loc_snippet = loc_match.group(1)
            if LOCAL_LOCATION_RE.search(loc_snippet):
                detected_city = None
                break
            for slug_city, label in NON_ANTIOQUIA_CO_CITIES:
                if re.search(r"\b" + re.escape(slug_city) + r"\b", loc_snippet):
                    detected_city = label
                    break
            if detected_city:
                break

    if detected_city:
        ubic_norm = normalize_match_text(ubicacion)
        city_key = normalize_match_text(detected_city.split(",")[0])
        if LOCAL_LOCATION_RE.search(ubic_norm) or not ubic_norm or "colombia" == ubic_norm or city_key not in ubic_norm:
            job["ubicacion"] = detected_city
            job["ubicacion_corregida"] = True
            job["search_scope"] = "COLOMBIA"
    return job

def is_strong_technical_university_role(job):
    """True si la vacante cumple el filtro estricto universitario + señal técnica fuerte."""
    title = str(job.get("titulo") or "")
    desc = " ".join(str(job.get(k) or "") for k in ("perfil", "resumen_fuente", "descripcion_fuente"))
    if not job.get("_mision_generada"):
        desc += " " + str(job.get("mision") or "")
    if title_is_out_of_profile(title, desc, company=job.get("empresa", ""), url=job.get("url")):
        return False
    return has_university_and_technical_whitelist(
        title,
        descripcion=job.get("descripcion_fuente", ""),
        perfil=job.get("perfil", ""),
        resumen=job.get("resumen_fuente", ""),
        tipo_empleo=job.get("tipo_empleo", ""),
    )

# Otras carreras técnicas: el aviso entra solo si, además, nombra explícitamente una carrera núcleo afín
# (física, electrónica, eléctrica, mecatrónica, mecánica, electromecánica, control, materiales, sistemas/datos).
CARRERA_OTRA_RE = re.compile(
    r"\b(?:ambiental|alimentos|agr[ií]col|agron[oó]m|agroindustri|agropecuari|civil(?:es)?\b|obras\s+civiles|arquitect|"
    r"log[ií]stic|costos|abastecimiento|compras|zootecn|veterinari|nutrici|odontolog|"
    r"fisioterap|farmac|econom)",
    re.IGNORECASE,
)
CARRERA_AFIN_EXPLICITA_RE = re.compile(
    r"\b(?:ingenier[ií]a\s+(?:f[ií]sica|electr[oó]nica|el[eé]ctrica|mecatr[oó]nica|mec[aá]nica|electromec[aá]nica|"
    r"de\s+control|de\s+materiales|biom[eé]dica|de\s+telecomunicaciones|de\s+sistemas|qu[ií]mica)|"
    r"f[ií]sica|f[ií]sicos?|electr[oó]nica|mecatr[oó]nica|electromec[aá]nica|el[eé]ctrica|automatizaci[oó]n|"
    r"instrumentaci[oó]n|todas\s+las\s+ingenier[ií]as|cualquier\s+ingenier[ií]a|physics|electrical|"
    r"mechanical|mechatronics|electronics)\b",
    re.IGNORECASE,
)

# "Física" que no es la ciencia (inventarios físicos, toma física, estado físico, prototipos físicos, seguridad física...).
FISICA_FALSA_RE = re.compile(
    r"\b(?:seguridad|educaci[oó]n|actividad|terapia|rehabilitaci[oó]n|preparaci[oó]n|condici[oó]n|condiciones|cultura|persona|"
    r"toma|existencias?|inventarios?|conteos?|verificaci[oó]n|inspecci[oó]n|recepci[oó]n|entrega|distribuci[oó]n|alistamiento|"
    r"almacenamiento|bodega|planta|sede|tienda|punto|infraestructura|instalaci[oó]n|instalaciones|espacio|archivo|documentaci[oó]n|"
    r"integridad|presencia|carga|fuerza|esfuerzo|resistencia|apariencia|estructura|salud|discapacidad|capacidad|geograf[ií]a|acceso|ubicaci[oó]n|"
    r"caracter[ií]sticas?|propiedades?|acondicionamiento|mercanc[ií]as?|informaci[oó]n|evidencias?|unidades|productos?)\s+f[ií]sic[ao]s?\b|"
    r"\b(?:inventarios?|activos?|movimientos?|archivos?|documentos?|espacios?|prototipos?|medios?|controles?|recursos?|bienes|equipos?|materiales?|instalaciones|tiendas?|puntos?|sedes?|entregas?)\s+(?:digitales?\s+y\s+|virtuales?\s+y\s+|electr[oó]nicos?\s+y\s+)?f[ií]sicos?\b|"
    r"\bf[ií]sic[ao]s?\s+y\s+(?:digital(?:es)?|documental(?:es)?|mental(?:es)?|emocional(?:es)?|verbal(?:es)?|virtual(?:es)?|t[eé]cnic[oa]s?)\b|"
    r"\b(?:digital(?:es)?|documental(?:es)?|mental(?:es)?|emocional(?:es)?|virtual(?:es)?)\s+y\s+f[ií]sic[ao]s?\b|"
    r"\bestado\s+f[ií]sico\b|\bf[ií]sico\s+(?:deportiv|culturista)|\bentrenamiento\s+f[ií]sico\b",
    re.IGNORECASE,
)

def title_is_out_of_profile(title, descripcion=None, company=None, url=None):
    """True si el aviso es ajeno al perfil universitario de Ingeniería Física UNAL.

    Aplica en orden estricto:
    1) Lista negra estricta (hard-exclude) en título normalizado, slug de URL y trampas de descripción.
    2) Exclusión de cargos Senior/Principal/Lead o que exigen >= 2 años de experiencia.
    3) Exclusión de avisos exclusivos SENA / técnico / tecnólogo / etapa lectiva.
    4) Exclusión de áreas y carreras ajenas (civil, arquitectura, alimentos, finanzas, etc.) ANTES de rescate amplio.
    """
    title_str = str(title or "")
    title_norm = normalize_match_text(title_str)
    desc_str = str(descripcion or "")
    desc_norm = normalize_match_text(desc_str)
    url_slug_norm = normalize_match_text(urlparse(str(url or "")).path).replace("-", " ").replace("_", " ") if url else ""

    # 1. Lista negra estricta en título y slug de URL (sin tildes/minúsculas)
    if HARD_EXCLUDE_TITLE_RE.search(title_norm):
        return True
    if url_slug_norm and HARD_EXCLUDE_URL_SLUG_RE.search(url_slug_norm):
        return True
    if any(re.search(p, title_str, re.IGNORECASE) for p in EXCLUDED_ROLES):
        return True
    if FISICA_FALSA_RE.search(title_str):
        return True
    # 2. Trampas en descripción (ej. "Practicante de IT" cuyo rol real es "Asistente Administrativo – Almacén de Activos de TI")
    if desc_norm and HARD_EXCLUDE_DESC_RE.search(desc_norm):
        return True
    # 3. Cargos Senior / Principal / Lead o con >= 2 años de experiencia laboral
    if is_senior_or_experienced_role(title_str, desc_str if descripcion else None):
        return True
    # Descartar hoteles salvo ingeniería dura (física/electrónica/eléctrica/mecánica/datos/automatización).
    if company and HOTEL_COMPANY_RE.search(str(company)) and not CARRERA_AFIN_EXPLICITA_RE.search(title_str):
        return True
    # 4. Vacantes exclusivas de nivel técnico/tecnólogo SENA en título, URL O descripción.
    if is_sena_or_tech_only(title_str, descripcion, url=url):
        return True
    if re.search(r"mantenimiento\s+de\s+(?:equipos\s+de\s+)?c[oó]mputo|mantenimiento\s+de\s+computadores|ensamble\s+y\s+mantenimiento|mesa\s+de\s+ayuda|help\s*desk", title_str, re.IGNORECASE):
        return True
    # Descartar soporte técnico PC / mesa de ayuda nivel 1 escondidos bajo "Aprendiz de Sistemas" o "Practicante TI".
    if descripcion and re.search(
        r"mesa\s+de\s+ayuda|help\s*desk|equipos\s+de\s+c[oó]mputo\s+e\s+impresoras|"
        r"soporte\s+t[eé]cnico,?\s+mantenimiento\s+de\s+equipos",
        desc_str,
        re.IGNORECASE,
    ) and not re.search(r"\b(?:ingenier[ií]a|desarrollo\s+de\s+software|ciencia\s+de\s+datos|ciberseguridad|automatizaci[oó]n|electr[oó]nica)\b", title_str, re.IGNORECASE):
        return True
    # Títulos inequívocamente de áreas ajenas (Marketing, SST, Archivo, Hotelería, Deportes, Finanzas no cuantitativas, etc.)
    if TITULO_AJENO_ESTRICTO_RE.search(title_str):
        return True
    if re.search(r"\bfinanzas\b", title_norm) and not re.search(r"\b(?:cuantitativ|actuar|datos|data|analitic|software|desarroll|python|ingenier)\b", title_norm):
        return True
    if re.search(r"\b(?:gesti[oó]n\s+humana|talento\s+humano|administraci[oó]n\s+de\s+empresas|adm\.?\s+de\s+empresas)\b", title_str, re.IGNORECASE) and not TITULO_DATOS_O_ING_RE.search(title_str):
        return True
    if re.search(r"\bcalidad\s+(?:y\s+)?bpm\b|inocuidad\s+alimentaria|ingenier[ií]a\s+de\s+alimentos", f"{title_str} {desc_str}", re.IGNORECASE) and not CARRERA_AFIN_EXPLICITA_RE.search(f"{title_str} {desc_str}"):
        return True
    # 5. Revisar otras carreras ajenas (civil, arquitectura, alimentos, ambiental, etc.) ANTES de CARRERA_AFIN_RE
    # para que palabras genéricas como "engineer" en "Civil Engineer Intern" no las rescaten por error.
    if CARRERA_OTRA_RE.search(title_str):
        if not CARRERA_AFIN_EXPLICITA_RE.search(title_str) and not (descripcion and CARRERA_AFIN_EXPLICITA_RE.search(desc_str)):
            return True
    if CARRERA_AFIN_RE.search(title_str):
        return False
    if CARRERA_NO_AFIN_RE.search(title_str):
        return True
    if descripcion is not None and title_is_generic_program(title_str):
        if CARRERA_NO_AFIN_RE.search(desc_str) and not CARRERA_AFIN_EXPLICITA_RE.search(desc_str):
            return True
    return False

GENERIC_TITLE_FILLER_RE = re.compile(
    r"\b(?:universitari[oa]s?|profesional(?:es)?|t[eé]cnic[oa]s?|tecn[oó]log[oa]s?|programa|convocatoria|semillero|talento\s+joven|"
    r"de|del|en|para|y|o|la|el|los|las|a|e|intern(?:ship)?s?|student|summer|fall|spring|fy\d+|"
    r"20\d\d(?:-[12i]+)?|i{1,2})\b|[\d\W_]+",
    re.IGNORECASE,
)

def title_is_generic_program(title):
    """True si el título solo dice 'practicante(s)/programa/año/ciudad' sin un área concreta."""
    rest = PRACTICE_RE.sub(" ", title)
    rest = LOCAL_LOCATION_RE.sub(" ", rest)
    rest = re.sub(r"\bcolombia\b", " ", rest, flags=re.IGNORECASE)
    rest = GENERIC_TITLE_FILLER_RE.sub(" ", rest)
    return not rest.strip()

TERMINOS_FISICA_RE = re.compile(
    r"\b(?:"
    r"f[ií]sic[oa]s?|fisicoqu[ií]mic[oa]s?|biof[ií]sic[oa]s?|geof[ií]sic[oa]s?|astrof[ií]sic[oa]s?|"
    r"physics|physicists?|physical\s+(?:sciences?|modeling|chemistry|optics|phenomena|processes|measurements?)|"
    r"metrolog[ií]a|metrology|metr[oó]log[oa]s?|cu[aá]ntic[ao]s?|quantum|espectroscop[ií]a|spectroscopy|difracci[oó]n|"
    r"dosimetr[ií]a|dosimetry|protecci[oó]n\s+radiol[oó]gica|radiaciones\s+ionizantes|radiation\s+effects|"
    r"nanotecnolog[ií]a|nanotechnology|fot[oó]nica|photonics"
    r")\b",
    re.IGNORECASE,
)

PERFIL_GENERADO_RE = re.compile(r"^Ingenier[ií]a F[ií]sica, .* o afines$")

def mentions_physics_science(title, full_text):
    """Detecta cualquier mención real a Física, Físico(a), Investigador Físico, Fisicoquímica, Metrología, etc.
    después de filtrar las expresiones no científicas ('inventario físico', 'toma física', 'estado físico', etc.).
    """
    clean_text = FISICA_FALSA_RE.sub(" ", f"{title or ''} {full_text or ''}")
    return bool(TERMINOS_FISICA_RE.search(clean_text))

def matches_keyword(keyword, text):
    """Verifica si una palabra clave coincide respetando límites de palabra para términos cortos."""
    kw_clean = keyword.strip().lower()
    if len(kw_clean) <= 4 or kw_clean in ["stem", "datos", "data", "cad", "ia", "ai", "pcb", "daq", "plc", "gum", "iot", "spi", "i2c", "sql", "sem", "drx"]:
        return bool(re.search(r'(?:\b|_)' + re.escape(kw_clean) + r'(?:\b|_)', text, re.IGNORECASE))
    return kw_clean in text.lower()

def normalize_match_text(value):
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))

# Sinónimos cortos o de profesión en listas de carreras ("mecánico, químico, control, electrónico...")
CAREER_ALIASES = {
    "ingenieria electronica": ["ingenieria electronica", "ingeniero electronico", "electronica", "electronico"],
    "ingenieria mecatronica": ["ingenieria mecatronica", "ingeniero mecatronico", "mecatronica", "mecatronico"],
    "ingenieria electromecanica": ["ingenieria electromecanica", "ingeniero electromecanico", "electromecanica", "electromecanico"],
    "tecnologia electromecanica": ["tecnologia electromecanica", "tecnologia en electromecanica", "tecnologo electromecanico", "tecnologa electromecanica"],
    "ingenieria de control": ["ingenieria de control", "ingeniero de control", "control y automatizacion", "control"],
    "ingenieria mecanica": ["ingenieria mecanica", "ingeniero mecanico", "mecanica", "mecanico"],
    "ingenieria electrica": ["ingenieria electrica", "ingeniero electrico", "ingeniero electricista", "electrica", "electricista"],
    "ingenieria quimica": ["ingenieria quimica", "ingeniero quimico", "quimica", "quimico"],
    "ingenieria de materiales": ["ingenieria de materiales", "ingeniero de materiales", "ciencia de materiales"],
    "ingenieria de sistemas": ["ingenieria de sistemas", "ingeniero de sistemas", "ciencias de la computacion"],
    "ingenieria biomedica": ["ingenieria biomedica", "ingeniero biomedico", "bioingenieria", "biomedica"],
    "ingenieria en telecomunicaciones": ["ingenieria en telecomunicaciones", "ingenieria de telecomunicaciones", "telecomunicaciones"],
    "matematicas": ["matematicas", "matematica", "matematico"],
    "estadistica": ["estadistica", "estadistico"],
}

MULTI_CAREER_NEIGHBOR_RE = re.compile(
    r"\b(?:ingenier[ií]a|ingenier[oa]s?|matem[aá]tic[ao]s?|estad[ií]stic[ao]s?|f[ií]sic[ao]s?|"
    r"mec[aá]nic[ao]s?|electr[oó]nic[ao]s?|el[eé]ctric[ao]s?|electricistas?|mecatr[oó]nic[ao]s?|electromec[aá]nic[ao]s?|"
    r"qu[ií]mic[ao]s?|de\s+control|materiales|sistemas|ciencia\s+de\s+datos|telecomunicaciones|biom[eé]dic[ao]s?)\b"
)

def career_is_requested_as_related(career, text):
    """Habilita una carrera espejo cuando se vincula con 'afines/relacionadas' o aparece en una lista multidisciplinaria de carreras."""
    normalized_career = normalize_match_text(career).strip()
    normalized_text = normalize_match_text(text)
    if not normalized_career or normalized_career in {"fisica", "ingenieria fisica", "todas las ingenierias"}:
        return False
    variants = CAREER_ALIASES.get(normalized_career, [normalized_career])
    related_pattern = re.compile(
        r"\b(?:afines?|relacionad[oa]s?|similares?|related\s+(?:field|fields|discipline|disciplines|major|majors)|or\s+equivalent)\b"
    )
    list_context_pattern = re.compile(
        r"\b(?:carreras?|estudiantes?|profesional(?:es)?|formaci[oó]n|pregrado|perfil|ingenier[ií]as?|ingenier[oa]s?|practicantes?|aprendiz)\b"
    )
    for variant in variants:
        career_pattern = re.compile(r"(?<![a-z0-9])" + re.escape(variant) + r"(?![a-z0-9])")
        for match in career_pattern.finditer(normalized_text):
            start = max(0, match.start() - 120)
            end = min(len(normalized_text), match.end() + 180)
            window = normalized_text[start:end]
            if related_pattern.search(window):
                return True
            # Si es una lista enumerada de varias disciplinas ("matemáticas, física, química" o "mecánico, químico, control, electrónico")
            clause_left = normalized_text[max(0, match.start() - 80):match.start()].rsplit(".", 1)[-1]
            clause_right = normalized_text[match.end():min(len(normalized_text), match.end() + 80)].split(".", 1)[0]
            clause = f"{clause_left} {clause_right}"
            if list_context_pattern.search(window):
                neighbors = {m.group(0) for m in MULTI_CAREER_NEIGHBOR_RE.finditer(clause) if m.group(0) not in variant}
                if len(neighbors) >= 2:
                    return True
    return False

def load_json(filepath):
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def canonical_job_url(url):
    """Normaliza enlaces para evitar perder o duplicar una vacante por tracking."""
    parsed = urlparse(str(url or "").strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = unquote(parsed.path).rstrip("/")
    # co.linkedin.com y www.linkedin.com apuntan al mismo aviso: se usa su id.
    linkedin_id = re.search(r"(\d{8,})$", path) if host.endswith("linkedin.com") else None
    if linkedin_id:
        return f"linkedin.com/jobs/view/{linkedin_id.group(1)}"
    id_param = re.search(r"(?:^|&)(gh_jid|jobid|job_id|id)=([^&]+)", parsed.query, re.IGNORECASE)
    if id_param:
        return f"{host}{path}?{id_param.group(1).lower()}={id_param.group(2)}".lower()
    return f"{host}{path}".lower()

EMPRESA_RELLENO = {
    "sas", "sa", "s", "a", "ltda", "abs", "adc", "colombia", "de", "del", "la", "el", "grupo", "cia", "y",
    "inc", "corporativo", "co", "tiendas", "industrias", "compania", "laboratorio", "laboratorios", "latam",
    "asociacion", "caja", "colombiana", "subsidio", "familiar", "servicios", "sociedad",
}
EMPRESA_ANONIMA_RE = re.compile(r"confidencial|por identificar|agencia de empleo|servicio de empleo|magneto empleos")
# Portales cuyo enlace abre sin iniciar sesión van primero al elegir el duplicado que se publica.
PRIORIDAD_FUENTE = ("magneto", "computrabajo", "elempleo", "portal corporativo", "convocatoria")

TITULO_RELLENO_DUP = {
    "de", "del", "en", "y", "o", "para", "la", "el", "los", "las", "a",
    "medellin", "antioquia", "envigado", "sabaneta", "itagui", "bello", "rionegro", "bogota", "colombia",
    "2026", "2027", "i", "ii", "1", "2", "adc", "remote", "remoto",
}
ABURRA_CIUDADES_DUP = {
    "medellin", "envigado", "itagui", "sabaneta", "bello", "caldas",
    "la estrella", "copacabana", "girardota", "barbosa", "antioquia",
}
BOGOTA_CIUDADES_DUP = {
    "bogota", "bogota d c", "fontibon", "chapinero", "usaquen", "suba",
    "chia", "soacha", "cota", "colombia",
}

def clave_duplicado(job):
    """Clave (título, empresa, zona) para reconocer el mismo aviso en varios portales."""
    def tokens(value):
        return [t for t in re.split(r"[^a-z0-9]+", normalize_match_text(value)) if t]
    empresa_raw = normalize_match_text(job.get("empresa"))
    if not empresa_raw or EMPRESA_ANONIMA_RE.search(empresa_raw):
        return None
    empresa = [t for t in tokens(empresa_raw) if t not in EMPRESA_RELLENO]
    # Quitar conectores, ciudades y años sueltos para fusionar avisos gemelos entre portales.
    titulo = [t for t in tokens(job.get("titulo")) if t not in TITULO_RELLENO_DUP and not (t.isdigit() and len(t) == 1)]
    ciudad_raw = " ".join(tokens(str(job.get("ubicacion") or "").split(",")[0].split("·")[0]))
    if ciudad_raw in ABURRA_CIUDADES_DUP:
        zona = "aburra"
    elif ciudad_raw in BOGOTA_CIUDADES_DUP:
        zona = "bogota_co"
    else:
        zona = ciudad_raw
    if not empresa or not titulo:
        return None
    return (" ".join(titulo), empresa[0], zona)

def deduplicate_across_sources(jobs):
    """Deja una sola tarjeta por aviso cuando varios portales publican la misma práctica."""
    def calidad(job):
        fuente = normalize_match_text(job.get("fuente"))
        return (
            bool(job.get("curada")),
            bool(job.get("encontrada_ultima_corrida")),
            any(p in fuente for p in PRIORIDAD_FUENTE),
            bool(job.get("compensacion")),
            len(str(job.get("descripcion_fuente") or "")),
        )
    grupos = {}
    unicos = []
    for job in jobs:
        clave = clave_duplicado(job)
        if clave is None:
            unicos.append(job)
        else:
            grupos.setdefault(clave, []).append(job)
    for grupo in grupos.values():
        grupo.sort(key=calidad, reverse=True)
        mejor = grupo[0]
        if len(grupo) > 1:
            fechas = [j.get("primera_deteccion") for j in grupo if j.get("primera_deteccion")]
            if fechas:
                mejor["primera_deteccion"] = min(fechas)
            mejor["otras_fuentes"] = [
                {"fuente": j.get("fuente", ""), "url": j.get("url", "")} for j in grupo[1:]
            ]
        else:
            mejor.pop("otras_fuentes", None)
        unicos.append(mejor)
    return unicos

# Días que se conserva una vacante que dejó de aparecer en las búsquedas
# (sigue sujeta a la verificación en vivo del enlace en cada corrida).
DIAS_RETENCION_SIN_REAPARECER = 2
DIAS_HISTORIAL_DETECCIONES = 120
MAX_DIAS_PUBLICACION = 30

def _valid_iso_date(value):
    s = str(value or "").strip()[:10]
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        try:
            datetime.fromisoformat(s)
            return s
        except ValueError:
            return ""
    return ""

def load_detection_history():
    """Carga mapa {canonical_url: primera_deteccion} para no marcar como 'Nueva' una vacante ya vista."""
    raw = load_json(HISTORIAL_DETECCIONES_PATH)
    if not isinstance(raw, dict):
        return {}
    today = datetime.now().date()
    clean = {}
    for k, v in raw.items():
        d_str = _valid_iso_date(v)
        if not k or not d_str:
            continue
        try:
            if (today - datetime.fromisoformat(d_str).date()).days <= DIAS_HISTORIAL_DETECCIONES:
                clean[k] = d_str
        except ValueError:
            continue
    return clean

def save_detection_history(jobs, existing_history=None):
    """Persiste la fecha más antigua de detección de cada vacante vista (ventana de 120 días)."""
    history = dict(existing_history) if isinstance(existing_history, dict) else load_detection_history()
    today = datetime.now().date()
    for j in jobs if isinstance(jobs, list) else []:
        key = canonical_job_url(j.get("url"))
        d_str = _valid_iso_date(j.get("primera_deteccion")) or today.isoformat()
        if not key:
            continue
        prev = _valid_iso_date(history.get(key))
        history[key] = min(prev, d_str) if prev else d_str
    pruned = {}
    for k, v in history.items():
        d_str = _valid_iso_date(v)
        if not d_str:
            continue
        if (today - datetime.fromisoformat(d_str).date()).days <= DIAS_HISTORIAL_DETECCIONES:
            pruned[k] = d_str
    with open(HISTORIAL_DETECCIONES_PATH, "w", encoding="utf-8") as f:
        json.dump(pruned, f, ensure_ascii=False, indent=2, sort_keys=True)
    return pruned

def merge_job_snapshots(current_jobs, previous_jobs, detection_history=None):
    """Conserva vacantes previas si el portal no las devolvió en esta corrida."""
    today = datetime.now().date()
    history = detection_history if isinstance(detection_history, dict) else load_detection_history()
    merged = {}
    detail_fields = (
        "perfil", "compensacion", "resumen_fuente", "descripcion_fuente",
        "fecha_publicacion", "fecha_cierre_iso", "tipo_empleo", "modalidad",
        "alcance_geografico",
    )
    for source in current_jobs:
        key = canonical_job_url(source.get("url"))
        if not key:
            continue
        if key not in merged:
            item = dict(source)
            merged[key] = item
        else:
            item = merged[key]
            for field, value in source.items():
                if value not in (None, "", [], {}):
                    item[field] = value
        item["encontrada_ultima_corrida"] = True
        item["ultima_deteccion"] = today.isoformat()
        item.pop("estado_vigencia", None)

    for source in previous_jobs if isinstance(previous_jobs, list) else []:
        key = canonical_job_url(source.get("url"))
        if not key:
            continue
        if key not in merged:
            # Las curadas (destacadas y convocatorias institucionales) siempre
            # pasan la verificación; si salieron de su lista, ya no van.
            if source.get("curada"):
                continue
            try:
                last_seen = datetime.fromisoformat(source.get("ultima_deteccion", "")).date()
            except ValueError:
                last_seen = today
            if (today - last_seen).days > DIAS_RETENCION_SIN_REAPARECER:
                continue
            item = dict(source)
            item["encontrada_ultima_corrida"] = False
            item["ultima_deteccion"] = last_seen.isoformat()
            item["estado_vigencia"] = "No reapareció en esta búsqueda; revisar vigencia en la fuente"
            merged[key] = item
        else:
            item = merged[key]
            candidatos_fecha = [
                _valid_iso_date(item.get("primera_deteccion")),
                _valid_iso_date(source.get("primera_deteccion")),
            ]
            candidatos_fecha = [c for c in candidatos_fecha if c]
            if candidatos_fecha:
                item["primera_deteccion"] = min(candidatos_fecha)
            for field in detail_fields:
                if item.get(field) in (None, "", [], {}) and source.get(field) not in (None, "", [], {}):
                    item[field] = source[field]
    for key, item in merged.items():
        candidatos_fecha = [
            _valid_iso_date(item.get("primera_deteccion")),
            _valid_iso_date(history.get(key)),
        ]
        candidatos_fecha = [c for c in candidatos_fecha if c]
        item["primera_deteccion"] = min(candidatos_fecha) if candidatos_fecha else today.isoformat()
    return list(merged.values())

EMPRESAS_OBJETIVO_PATH = os.path.join(BASE_DIR, "empresas_objetivo.json")
EMPRESAS_ANTIOQUIA_PATH = os.path.join(BASE_DIR, "empresas_antioquia.json")
_target_company_re = None

def load_target_companies():
    """Empresas objetivo (empresas_objetivo.json) más el directorio de Antioquia."""
    names = [item.get("empresa") for item in load_json(EMPRESAS_OBJETIVO_PATH) or [] if isinstance(item, dict)]
    for item in load_json(EMPRESAS_ANTIOQUIA_PATH) or []:
        if isinstance(item, dict) and item.get("empresa"):
            names.append(re.sub(r"\s*\(.*?\)", "", item["empresa"]).strip())
    return list(dict.fromkeys(name.strip() for name in names if name and name.strip()))

def company_is_target(company):
    global _target_company_re
    if _target_company_re is None:
        alternatives = sorted({normalize_match_text(n) for n in load_target_companies()}, key=len, reverse=True)
        pattern = "|".join(re.escape(n) for n in alternatives if n)
        _target_company_re = re.compile(rf"(?<![a-z0-9])(?:{pattern})(?![a-z0-9])") if pattern else re.compile(r"(?!x)x")
    return bool(_target_company_re.search(normalize_match_text(company)))

# Presupuesto de 5 h 30 min: el job de GitHub muere a los 360 min y, después de
# este límite, aún faltan búsquedas web, verificación, guardado y git push.
BOT_START_TIME = time.time()
MAX_RUNTIME_SECONDS = 330 * 60

def time_budget_exceeded(margin_seconds=0):
    return (time.time() - BOT_START_TIME) >= (MAX_RUNTIME_SECONDS - margin_seconds)

# LinkedIn responde 429 si recibe más de ~10 consultas seguidas. Antes el bot
# tomaba ese 429 como "cero resultados" y perdía casi todas sus búsquedas.
LINKEDIN_MIN_INTERVAL = 4.0
LINKEDIN_STATS = Counter()
_linkedin_lock = threading.Lock()
_linkedin_next_allowed = [0.0]
LINKEDIN_CLOSED_RE = re.compile(
    r"no longer accepting applications|ya no se aceptan solicitudes|ya no acepta solicitudes|"
    r"este empleo ya no est[aá] disponible|applications are closed|solicitudes cerradas|"
    r"closed-job|apply-button--disabled",
    re.IGNORECASE,
)

def linkedin_get(url, retries=3):
    """GET a LinkedIn respetando el intervalo mínimo sin apilar esperas entre hilos."""
    for attempt in range(retries):
        if time_budget_exceeded():
            LINKEDIN_STATS["omitida por presupuesto de tiempo"] += 1
            return None
        with _linkedin_lock:
            now = time.time()
            slot = max(now, _linkedin_next_allowed[0])
            _linkedin_next_allowed[0] = slot + LINKEDIN_MIN_INTERVAL
            wait = slot - now
        if wait > 0:
            time.sleep(wait)
        try:
            response = requests.get(url, headers=HEADERS, timeout=12)
        except requests.RequestException:
            LINKEDIN_STATS["error de red"] += 1
            continue
        if response.status_code == 429:
            LINKEDIN_STATS["429 (reintento)"] += 1
            backoff = 15 * (attempt + 1)
            with _linkedin_lock:
                _linkedin_next_allowed[0] = max(_linkedin_next_allowed[0], time.time() + backoff)
            continue
        LINKEDIN_STATS[f"HTTP {response.status_code}"] += 1
        return response
    LINKEDIN_STATS["perdida tras reintentos"] += 1
    return None

def html_to_text(raw_html):
    text = re.sub(r"<(?:script|style)[^>]*>.*?</(?:script|style)>", " ", raw_html or "", flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<br\s*/?>|</p>|</li>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()

def _company_matches_query(card_company, card_title, required_company):
    """Verifica que una búsqueda por empresa en LinkedIn corresponda realmente a esa empresa."""
    if not required_company:
        return True
    req_norm = normalize_match_text(required_company).strip()
    if not req_norm:
        return True
    haystack = f"{normalize_match_text(card_company)} {normalize_match_text(card_title)}"
    if req_norm in haystack:
        return True
    tokens = [t for t in re.split(r"\s+", req_norm) if len(t) >= 4 and t not in {"colombia", "grupo", "empresas", "compania", "corporacion", "antioquia", "medellin"}]
    return bool(tokens) and all(t in haystack for t in tokens[:2])

def scrape_linkedin_query(query, location="Antioquia, Colombia", pages=1, required_company=None):
    """Consulta la API pública guest de LinkedIn Jobs (10 avisos por página, filtrando último mes f_TPR=r2592000)."""
    results = []
    for start in range(0, pages * 10, 10):
        if time_budget_exceeded(margin_seconds=300):
            break
        url = (
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={quote(query)}&location={quote(location)}&f_TPR=r2592000&start={start}"
        )
        r = linkedin_get(url, retries=2)
        if r is None or r.status_code != 200:
            break
        cards = re.findall(r'<div class="base-card[^"]*"[^>]*>(.*?)</li>', r.text, re.DOTALL)
        if not cards:
            break
        for card in cards:
            title_m = re.search(r'<h3[^>]*class="[^"]*base-search-card__title[^"]*"[^>]*>\s*([^<]+)\s*</h3>', card)
            comp_m = re.search(r'<h4[^>]*class="[^"]*base-search-card__subtitle[^"]*"[^>]*>.*?<a[^>]*>\s*([^<]+)\s*</a>', card, re.DOTALL)
            if not comp_m:
                comp_m = re.search(r'<h4[^>]*class="[^"]*base-search-card__subtitle[^"]*"[^>]*>\s*([^<]+)\s*</h4>', card)
            loc_m = re.search(r'<span[^>]*class="[^"]*job-search-card__location[^"]*"[^>]*>\s*([^<]+)\s*</span>', card)
            link_m = re.search(r'<a[^>]*class="[^"]*base-card__full-link[^"]*"[^>]*href="([^"]+)"', card)
            date_m = re.search(r'<time[^>]*datetime="([^"]+)"[^>]*>\s*([^<]+)\s*</time>', card)

            title = unescape(title_m.group(1).strip()) if title_m else ""
            company = unescape(comp_m.group(1).strip()) if comp_m else "Empresa Confidencial"
            loc = unescape(loc_m.group(1).strip()) if loc_m else "Ubicación por confirmar"
            link = link_m.group(1).split("?")[0] if link_m else ""
            iso_date = date_m.group(1).strip() if date_m else ""
            pub_date = date_m.group(2).strip() if date_m else "Reciente"
            if not title or not link:
                continue
            if required_company and not _company_matches_query(company, title, required_company):
                continue
            # Se descartan desde el título los roles ajenos para no gastar
            # consultas de detalle en ellos.
            if title_is_out_of_profile(title):
                continue

            if iso_date:
                try:
                    if (datetime.now().date() - datetime.fromisoformat(iso_date).date()).days > MAX_DIAS_PUBLICACION:
                        continue
                except ValueError:
                    pass

            job = {
                "titulo": re.sub(r"\s+", " ", title).strip(),
                "empresa": re.sub(r"\s+", " ", company).strip(),
                "ubicacion": re.sub(r"\s+", " ", loc).strip(),
                "url": link,
                "fecha_publicacion": iso_date or pub_date,
                "fuente": "LinkedIn Jobs",
            }
            id_m = re.search(r"(\d{8,})$", link)
            if id_m:
                job["linkedin_id"] = id_m.group(1)
            if location == "Colombia":
                job["search_scope"] = "COLOMBIA"
            results.append(job)
        # Si LinkedIn devolvió menos de 10 tarjetas, no existen más páginas para esta consulta.
        if len(cards) < 10:
            break
    return results

def enrich_linkedin_job(job):
    """Lee el detalle público del aviso: confirma que sigue abierto y trae la descripción.

    Siempre consulta el detalle en vivo en LinkedIn (el índice de búsqueda puede seguir
    devolviendo avisos que ya dicen 'Ya no se aceptan solicitudes').
    Si LinkedIn limita la tasa (HTTP 429) o hay falla temporal de red, solo se conserva
    si la vacante apareció en la corrida actual o es curada.
    """
    job_id = job.get("linkedin_id") or (re.search(r"(\d{8,})", job.get("url", "")) or [None, None])[1]
    if not job_id:
        return False
    if time_budget_exceeded():
        if job.get("encontrada_ultima_corrida") or job.get("curada"):
            job.setdefault("estado_vigencia", "Aviso detectado en LinkedIn (verificación diferida por tiempo)")
            return True
        return False
    r = linkedin_get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}", retries=2)
    if r is not None and r.status_code in (404, 410):
        return False
    if r is None or r.status_code != 200:
        # Ante bloqueo 429 o error transitorio de red, conservar solo si apareció en esta corrida o es curada.
        if job.get("encontrada_ultima_corrida") or job.get("curada"):
            job.setdefault("estado_vigencia", "Aviso detectado en LinkedIn (detalle pendiente por límite de tasa)")
            LINKEDIN_STATS["conservada ante 429/red"] += 1
            return True
        return False
    page = r.text
    if LINKEDIN_CLOSED_RE.search(page):
        LINKEDIN_STATS["descartada por cerrada"] += 1
        return False
    desc_m = re.search(r'show-more-less-html__markup[^>]*>(.*?)</div>', page, re.DOTALL)
    if desc_m:
        job["descripcion_fuente"] = html_to_text(desc_m.group(1))[:2500]
    criteria = re.findall(
        r'description__job-criteria-subheader[^>]*>\s*([^<]+?)\s*</h3>\s*<span[^>]*>\s*([^<]+?)\s*</span>',
        page,
    )
    for label, value in criteria:
        if re.search(r"tipo de empleo|employment type", label, re.IGNORECASE):
            job["tipo_empleo"] = value.strip()
    job["estado_vigencia"] = "Aviso abierto en LinkedIn al momento del rastreo"
    return True

def scrape_computrabajo_query(query, pages=2, scope="antioquia"):
    """Consulta prácticas en Computrabajo Antioquia o nivel nacional (20 avisos por página)."""
    results = []
    for page in range(1, pages + 1):
        if scope == "nacional":
            url = f"https://co.computrabajo.com/ofertas-de-trabajo/?q={quote(query)}&p={page}"
        else:
            url = f"https://co.computrabajo.com/empleos-en-antioquia?q={quote(query)}&p={page}"
        page_results = _scrape_computrabajo_page(url, scope=scope)
        results.extend(page_results)
        if len(page_results) < 20:
            break
        time.sleep(1.8)
    return results

def _scrape_computrabajo_page(url, scope="antioquia"):
    try:
        r = requests.get(url, headers=HEADERS, timeout=6)
        if r.status_code != 200:
            return []
        offers = re.findall(r'<article[^>]*id="([^"]+)"[^>]*>(.*?)</article>', r.text, re.DOTALL)
        results = []
        for oid, content in offers:
            t_m = re.search(r'<a class="js-o-link fc_base"[^>]*href="([^"]+)"[^>]*>\s*([^<]+)\s*</a>', content)
            if not t_m:
                continue
            href = "https://co.computrabajo.com" + t_m.group(1).split("#")[0]
            title = unescape(t_m.group(2).strip())
            c_m = re.search(r'offer-grid-article-company-url[^>]*>\s*([^<]+)\s*</a>', content)
            comp = unescape(c_m.group(1).strip()) if c_m else "Empresa Confidencial"
            loc_m = re.search(r'<p class="fs16 fc_base mt5">\s*<span[^>]*>\s*([^<]+)\s*</span>', content)
            loc = unescape(loc_m.group(1).strip()) if loc_m else ("Colombia" if scope == "nacional" else "Medellín, Antioquia")
            sal_m = re.search(r'icon\s+i_salary[^>]*></span>\s*([^<]+)', content)
            sal_txt = unescape(sal_m.group(1).strip()) if sal_m else ""
            if sal_txt:
                sal_txt = re.sub(r",00\b|\(Mensual\)", "", sal_txt, flags=re.IGNORECASE).strip()
            mod_m = re.search(r'icon\s+i_home(?:_office)?[^>]*></span>\s*([^<]+)', content)
            mod_txt = unescape(mod_m.group(1).strip()) if mod_m else ""
            job = {
                "titulo": title,
                "empresa": comp,
                "ubicacion": f"{loc} · {mod_txt.lower()}" if mod_txt and mod_txt.lower() not in loc.lower() else loc,
                "modalidad": mod_txt,
                "compensacion": sal_txt,
                "url": href,
                "fecha_publicacion": "Reciente",
                "fuente": "Computrabajo"
            }
            if scope == "nacional" and not LOCAL_LOCATION_RE.search(loc):
                job["search_scope"] = "COLOMBIA"
            results.append(job)
        return results
    except Exception:
        return []

def scrape_magneto_query(query, pages=4):
    """Consulta Magneto365 en todo Colombia; el filtro de ubicación/modalidad se aplica después."""
    results = []
    for page in range(1, pages + 1):
        page_results = _scrape_magneto_page(query, page)
        results.extend(page_results)
        if len(page_results) < 20:
            break
        time.sleep(2.0)
    return results

def _scrape_magneto_page(query, page):
    api_url = "https://api.magneto365.com/jobs/v1/public/jobs/search"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Origin": "https://www.magneto365.com",
        "Referer": "https://www.magneto365.com/",
        "Accept": "application/json, text/plain, */*"
    }
    params = {
        "device": "desktop",
        "paginator[page]": page,
        "paginator[pageSize]": 20,
        "order[field]": "publish_date",
        "order[order]": "DESC",
        "queries[0][field]": "all",
        "queries[0][term]": query,
        "country": "co"
    }
    antioquia_cities = {
        "medellín", "medellin", "envigado", "itagüí", "itagui", "bello", "sabaneta",
        "la estrella", "copacabana", "girardota", "caldas", "barbosa", "rionegro",
        "guarne", "marinilla", "apartadó", "apartado", "cisneros", "antioquia",
        "retiro", "el retiro", "el carmen de viboral", "carmen de viboral", "puerto berrío"
    }
    try:
        r = requests.get(api_url, params=params, headers=headers, timeout=6)
        if r.status_code != 200:
            return []
        data = r.json()
        rows = data.get("rows", [])
        today_iso = datetime.now().date().isoformat()
        results = []
        for row in rows:
            slug = row.get("jobSlug")
            title = (row.get("title") or "").strip()
            if not slug or not title:
                continue
            row_status = str(row.get("status") or "").strip().lower()
            if row_status and row_status != "published":
                continue
            unpub = str(row.get("unpublishDate") or "").split("T")[0].strip()
            if re.match(r"^\d{4}-\d{2}-\d{2}$", unpub) and unpub <= today_iso:
                continue
            exp_iso = str(row.get("expirationDate") or "").split("T")[0].strip()
            if re.match(r"^\d{4}-\d{2}-\d{2}$", exp_iso) and exp_iso < today_iso:
                continue

            cities = row.get("cities") or []
            if isinstance(cities, list):
                city_str = ", ".join(cities)
                city_lower_list = [c.lower() for c in cities]
            else:
                city_str = str(cities)
                city_lower_list = [city_str.lower()]

            # En Magneto isRemote=True cubre ofertas remotas e híbridas.
            is_remote = bool(row.get("isRemote"))
            departments = row.get("departments") or []
            is_antioquia = "antioquia" in " ".join(departments).lower() or any(
                any(ac in c for ac in antioquia_cities) for c in city_lower_list
            )

            empresa = (row.get("companyName") or "Empresa Confidencial").strip()
            url = f"https://www.magneto365.com/co/empleos/{slug}"

            salary = row.get("salary") or 0
            comp = f"${salary:,.0f} COP".replace(",", ".") if salary and salary > 0 else ""

            pub_date = row.get("publishDate") or "Reciente"
            if "T" in pub_date:
                pub_date = pub_date.split("T")[0]

            raw_desc = row.get("description") or ""
            desc = re.sub(r'<[^>]+>', ' ', raw_desc)
            desc = re.sub(r'\s+', ' ', desc).strip()

            skills = row.get("skills") or []
            skills_names = [s.get("name") for s in skills if isinstance(s, dict) and s.get("name")]
            perfil = ", ".join(skills_names[:5]) if skills_names else ""

            job = {
                "titulo": title,
                "empresa": empresa,
                "ubicacion": (
                    f"{city_str or 'Colombia'}, Antioquia" if is_antioquia and "antioquia" not in city_str.lower()
                    else city_str or "Colombia"
                ) + (" · remoto o híbrido" if is_remote else ""),
                "modalidad": "Remoto o híbrido" if is_remote else "",
                "url": url,
                "fecha_publicacion": pub_date,
                "fuente": "Magneto365",
                "compensacion": comp,
                "perfil": perfil,
                "mision": desc[:250] if desc else "",
                "descripcion_fuente": desc[:2500] if desc else "",
            }
            if row.get("expirationDate"):
                job["fecha_cierre_iso"] = str(row["expirationDate"]).split("T")[0]
            results.append(job)
        return results
    except Exception:
        return []

def scrape_elempleo_query(query, scope="medellin", pages=1):
    """Consulta ofertas de prácticas de ingeniería en ElEmpleo.com usando rutas SEO oficiales /trabajo-{slug}/{ciudad}.

    Importante: NO anexar ?page=1 en la primera página porque ElEmpleo ignora la ruta SEO y devuelve ofertas sin filtrar.
    """
    results = []
    seen = set()
    slug = re.sub(r"[^a-z0-9]+", "-", normalize_match_text(query)).strip("-")
    if not slug:
        return results
    for page in range(1, pages + 1):
        suffix = f"/pagina-{page}" if page > 1 else ""
        if scope == "nacional":
            url = f"https://www.elempleo.com/co/ofertas-empleo/trabajo-{slug}{suffix}"
        elif scope == "antioquia":
            url = f"https://www.elempleo.com/co/ofertas-empleo/trabajo-{slug}/antioquia{suffix}"
        else:
            url = f"https://www.elempleo.com/co/ofertas-empleo/trabajo-{slug}/medellin{suffix}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=8)
            if r.status_code != 200:
                break
            pairs = re.findall(r'data-url="([^"]+)"\s+data-ga4-offerdata="([^"]+)"', r.text)
            if not pairs:
                break
            for raw_url, raw_json in pairs:
                try:
                    data = json.loads(unescape(raw_json))
                    clean_url = "https://www.elempleo.com" + raw_url.split("?")[0]
                    if clean_url in seen:
                        continue
                    seen.add(clean_url)
                    title = unescape(data.get("title", "")).strip()
                    if not title or not PRACTICE_RE.search(title):
                        continue
                    company = unescape(data.get("company", "")).strip() or "Empresa Confidencial"
                    loc = unescape(data.get("location", "").strip()) or "Ubicación por confirmar"
                    sal = data.get("salary", "").strip()
                    comp = sal if sal and "confidencial" not in sal.lower() and "convenir" not in sal.lower() else ""

                    if title and clean_url:
                        job = {
                            "titulo": title,
                            "empresa": company,
                            "ubicacion": loc,
                            "url": clean_url,
                            "fecha_publicacion": "Reciente",
                            "fuente": "ElEmpleo.com",
                            "compensacion": comp,
                        }
                        if scope == "nacional" and not LOCAL_LOCATION_RE.search(loc):
                            job["search_scope"] = "COLOMBIA"
                        results.append(job)
                except Exception:
                    continue
        except Exception:
            break
    return results

GETONBOARD_CATEGORIES = [
    "data-science-analytics",
    "programming",
    "machine-learning-ai",
    "sysadmin-devops-qa",
    "cybersecurity",
    "hardware-electronics",
]

def _parse_getonboard_items(items):
    results = []
    for item in items:
        attr = item.get("attributes", {})
        title = (attr.get("title") or "").strip()
        link = (item.get("links") or {}).get("public_url") or ""
        if not title or not link or not PRACTICE_RE.search(title):
            continue
        countries = [str(c) for c in (attr.get("countries") or [])]
        cities = [str(c) for c in (attr.get("location_cities") or [])]
        is_remote = bool(attr.get("remote"))
        is_colombia = (
            any("colombia" in c.lower() for c in countries)
            or any(LOCAL_LOCATION_RE.search(c) for c in cities)
            or (is_remote and (not countries or any(x in " ".join(countries).lower() for x in ("latam", "latin america", "worldwide", "anywhere"))))
        )
        if not is_colombia:
            continue
        comp_data = ((attr.get("company") or {}).get("data") or {}).get("attributes") or {}
        empresa = (comp_data.get("name") or "Empresa en GetOnBoard").strip()
        desc_raw = f"{attr.get('description') or ''} {attr.get('functions') or ''} {attr.get('desirable') or ''}"
        desc = html_to_text(desc_raw)[:2500]
        min_sal = attr.get("min_salary") or 0
        max_sal = attr.get("max_salary") or 0
        compensacion = f"${min_sal:,} - ${max_sal:,} USD/mes" if min_sal and max_sal else (f"${min_sal:,} USD/mes" if min_sal else "")
        loc_str = ", ".join(cities or countries) or "Colombia"
        if is_remote and "remot" not in loc_str.lower():
            loc_str = f"{loc_str} · remoto"
        pub_ts = attr.get("published_at")
        pub_date = datetime.fromtimestamp(pub_ts).date().isoformat() if isinstance(pub_ts, (int, float)) else "Reciente"
        job = {
            "titulo": title,
            "empresa": empresa,
            "ubicacion": loc_str,
            "modalidad": "Remoto" if is_remote else "",
            "url": link,
            "fecha_publicacion": pub_date,
            "fuente": "GetOnBoard",
            "compensacion": compensacion,
            "descripcion_fuente": desc,
            "mision": desc[:250] if desc else "",
        }
        if not LOCAL_LOCATION_RE.search(loc_str):
            job["search_scope"] = "COLOMBIA"
        results.append(job)
    return results

def scrape_getonboard_query(query):
    """Consulta la API pública de GetOnBoard (prácticas de Datos, IA, IoT y Software en Colombia y Remoto LatAm)."""
    url = f"https://www.getonbrd.com/api/v0/search/jobs?query={quote(query)}&per_page=30&page=1&expand=[\"company\"]"
    try:
        r = requests.get(url, headers=HEADERS, timeout=8)
        if r.status_code != 200:
            return []
        return _parse_getonboard_items(r.json().get("data", []))
    except Exception:
        return []

def scrape_getonboard_category(category):
    """Consulta una categoría técnica de GetOnBoard (endpoint estable cuando /search devuelve vacío)."""
    url = f"https://www.getonbrd.com/api/v0/categories/{category}/jobs?per_page=50&page=1&expand=[\"company\"]"
    try:
        r = requests.get(url, headers=HEADERS, timeout=8)
        if r.status_code != 200:
            return []
        return _parse_getonboard_items(r.json().get("data", []))
    except Exception:
        return []

GREENHOUSE_BOARDS = [
    ("databricks", "Databricks"),
    ("stripe", "Stripe"),
    ("cloudflare", "Cloudflare"),
    ("gitlab", "GitLab"),
    ("canonical", "Canonical"),
    ("vercel", "Vercel"),
    ("twilio", "Twilio"),
    ("datadog", "Datadog"),
    ("clara", "Clara"),
]

def scrape_greenhouse_board(board_tuple):
    """Consulta portales corporativos en Greenhouse (solo vacantes en Colombia)."""
    slug, company_name = board_tuple
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return []
        jobs = r.json().get("jobs", [])
        results = []
        for j in jobs:
            title = (j.get("title") or "").strip()
            link = (j.get("absolute_url") or "").strip()
            if not title or not link or not PRACTICE_RE.search(title):
                continue
            loc = ((j.get("location") or {}).get("name") or "").strip()
            is_col = bool(LOCAL_LOCATION_RE.search(loc) or "colombia" in loc.lower())
            if not is_col:
                continue
            desc = html_to_text(j.get("content") or "")[:2500]
            is_remote = bool(REMOTE_ONLY_RE.search(f"{title} {loc}"))
            updated = (j.get("updated_at") or "").split("T")[0] or "Reciente"
            results.append({
                "titulo": title,
                "empresa": company_name,
                "ubicacion": f"{loc} · remoto" if is_remote and "remote" not in loc.lower() else (loc or "Colombia"),
                "modalidad": "Remoto" if is_remote else "",
                "url": link,
                "fecha_publicacion": updated,
                "fuente": f"Portal corporativo {company_name} (Greenhouse)",
                "descripcion_fuente": desc,
                "mision": desc[:250] if desc else "",
                "search_scope": "LOCAL" if LOCAL_LOCATION_RE.search(loc) else "COLOMBIA",
            })
        return results
    except Exception:
        return []

SMARTRECRUITERS_COMPANIES = [
    ("SGS", "SGS"),
    ("BoschGroup", "Bosch Group"),
    ("Eurofins", "Eurofins"),
    ("AveryDennison", "Avery Dennison"),
    ("Sutherland", "Sutherland"),
    ("Continental", "Continental"),
    ("NielsenIQ", "NielsenIQ"),
    ("Experian", "Experian"),
    ("Endava", "Endava"),
]

def scrape_smartrecruiters_company(comp_tuple):
    """Consulta la API pública de SmartRecruiters filtrada directamente por Colombia (country=co)."""
    comp_id, comp_name = comp_tuple
    results = []
    seen = set()
    url = f"https://api.smartrecruiters.com/v1/companies/{comp_id}/postings"
    try:
        r = requests.get(url, params={"country": "co", "limit": 100}, headers=HEADERS, timeout=8)
        if r.status_code != 200:
            return []
        for p in r.json().get("content", []):
            pid = p.get("id")
            title = (p.get("name") or "").strip()
            if not pid or pid in seen or not title or not PRACTICE_RE.search(title):
                continue
            loc_obj = p.get("location") or {}
            city = (loc_obj.get("city") or "").strip()
            is_remote = bool(loc_obj.get("remote"))
            seen.add(pid)
            detail_url = f"https://api.smartrecruiters.com/v1/companies/{comp_id}/postings/{pid}"
            desc = ""
            apply_url = f"https://jobs.smartrecruiters.com/{comp_id}/{pid}"
            try:
                dr = requests.get(detail_url, headers=HEADERS, timeout=8)
                if dr.status_code == 200:
                    djson = dr.json()
                    apply_url = djson.get("postingUrl") or apply_url
                    sections = ((djson.get("jobAd") or {}).get("sections") or {})
                    raw_parts = [
                        (sections.get(k) or {}).get("text") or ""
                        for k in ("jobDescription", "qualifications", "additionalInformation")
                    ]
                    desc = html_to_text(" ".join(raw_parts))[:2500]
            except Exception:
                pass
            loc_label = f"{city}, Colombia" if city else "Colombia"
            if is_remote and "remot" not in loc_label.lower():
                loc_label = f"{loc_label} · remoto"
            pub_date = (p.get("releasedDate") or "").split("T")[0] or "Reciente"
            results.append({
                "titulo": title,
                "empresa": comp_name,
                "ubicacion": loc_label,
                "modalidad": "Remoto" if is_remote else "",
                "url": apply_url,
                "fecha_publicacion": pub_date,
                "fuente": f"Portal corporativo {comp_name} (SmartRecruiters)",
                "descripcion_fuente": desc,
                "mision": desc[:250] if desc else "",
                "search_scope": "LOCAL" if LOCAL_LOCATION_RE.search(loc_label) else "COLOMBIA",
            })
    except Exception:
        return []
    return results

def scrape_torre_opportunities():
    """Consulta la API pública de Torre.ai para pasantías y prácticas en Colombia (Antioquia o remoto)."""
    url = "https://search.torre.co/opportunities/_search/?size=30&offset=0"
    headers = {**HEADERS, "Accept": "application/json", "Content-Type": "application/json"}
    results = []
    seen = set()
    for term in ("practicante", "pasantia", "aprendiz", "intern Colombia"):
        payload = {
            "and": [
                {"keywords": {"term": term, "locale": "es"}},
                {"status": {"code": "open"}},
            ]
        }
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=10)
            if r.status_code != 200:
                continue
            for row in r.json().get("results", []):
                oid = row.get("id")
                title = (row.get("objective") or "").strip()
                if not oid or oid in seen or not title or not PRACTICE_RE.search(title):
                    continue
                locations = [str(x) for x in (row.get("locations") or [])]
                loc_str = ", ".join(locations)
                is_remote = bool(row.get("remote"))
                is_colombia = any("colombia" in l.lower() or LOCAL_LOCATION_RE.search(l) for l in locations)
                if not is_colombia:
                    continue
                seen.add(oid)
                orgs = row.get("organizations") or []
                empresa = (orgs[0].get("name") if orgs and isinstance(orgs[0], dict) else "Empresa en Torre.ai") or "Empresa en Torre.ai"
                comp_obj = (row.get("compensation") or {}).get("data") or {}
                min_amt = comp_obj.get("minAmount") or 0
                currency = comp_obj.get("currency") or "COP"
                compensacion = f"${min_amt:,.0f} {currency}".replace(",", ".") if min_amt else ""
                skills = [s.get("name") for s in (row.get("skills") or []) if isinstance(s, dict) and s.get("name")]
                perfil = ", ".join(skills[:6])
                job = {
                    "titulo": title,
                    "empresa": empresa.strip(),
                    "ubicacion": f"{loc_str or 'Colombia'} · remoto" if is_remote else (loc_str or "Colombia"),
                    "modalidad": "Remoto" if is_remote else "",
                    "url": f"https://torre.ai/postings/{oid}",
                    "fecha_publicacion": (str(row.get("created") or "").split("T")[0]) or "Reciente",
                    "fuente": "Torre.ai",
                    "compensacion": compensacion,
                    "perfil": perfil,
                    "descripcion_fuente": f"{title}. Habilidades: {perfil}",
                }
                if not LOCAL_LOCATION_RE.search(loc_str):
                    job["search_scope"] = "COLOMBIA"
                results.append(job)
        except Exception:
            continue
    return results

def scrape_firstjob_query(query):
    """Consulta convocatorias de prácticas y semilleros en FirstJob Colombia."""
    url = f"https://firstjob.me/ofertas?country[]=47&title={quote(query)}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=6)
        if r.status_code != 200:
            return []
        cards = re.findall(r'<div class="card-job[^>]*>.*?<a href="(/oferta/[^"]+)".*?<h6[^>]*>([^<]+)</h6>.*?<span class="card-job-top--company[^"]*">([^<]+)</span>', r.text, re.DOTALL)
        results = []
        for link, raw_title, raw_comp in cards:
            title = re.sub(r'<[^>]+>', '', raw_title).strip()
            comp = re.sub(r'<[^>]+>', '', raw_comp).strip()
            url_job = "https://firstjob.me" + link
            results.append({
                "titulo": title,
                "empresa": comp,
                "ubicacion": "Ubicación por confirmar",
                "url": url_job,
                "fecha_publicacion": "Reciente",
                "fuente": "FirstJob",
                "compensacion": "",
                "search_scope": "COLOMBIA",
                "alcance_geografico": "Oferta nacional; ciudad por confirmar"
            })
        return results
    except Exception:
        return []

PORTALES_WORKDAY_PATH = os.path.join(BASE_DIR, "portales_workday.json")
PORTALES_PANDAPE_PATH = os.path.join(BASE_DIR, "portales_pandape.json")
WORKDAY_BUSQUEDAS = [
    "intern Colombia",
    "practicante Colombia",
    "practicante Medellin",
    "pasantia Colombia",
]

def scrape_pandape_portal(portal):
    """Prácticas publicadas directamente en portales corporativos Pandapé de empresas de Antioquia y Colombia."""
    slug = portal.get("slug", "").strip()
    empresa = portal.get("empresa", "").strip()
    if not slug or not empresa:
        return []
    base = f"https://{slug}.pandape.computrabajo.com"
    detail_ids = set()
    for suffix in ("/?keyword=practicante", "/?keyword=aprendiz", "/"):
        try:
            r = requests.get(base + suffix, headers=HEADERS, timeout=8)
            if r.status_code != 200:
                continue
            for m in re.finditer(r'href="([^"]*/Detail/(\d+)[^"]*)"[^>]*>([^<]{0,120})<', r.text):
                oid = m.group(2)
                raw_t = unescape(m.group(3)).strip()
                if not raw_t or PRACTICE_RE.search(raw_t):
                    detail_ids.add(oid)
            # Algunas plantillas Pandapé anidan etiquetas <span>/<h2> dentro de <a href="/Detail/...">
            # por lo que la expresión anterior no captura el texto. Respaldar siempre con el ID.
            for oid in re.findall(r"/Detail/(\d+)", r.text)[:20]:
                detail_ids.add(oid)
        except Exception:
            continue
    results = []
    default_loc = portal.get("ubicacion", "Colombia")
    for oid in list(detail_ids)[:25]:
        url = f"{base}/Detail/{oid}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=8)
            if r.status_code != 200 or CLOSED_PAGE_RE.search(html_to_text(r.text)):
                continue
            mt = re.search(r"<h1[^>]*>(.*?)</h1>", r.text, re.DOTALL | re.IGNORECASE)
            title = html_to_text(mt.group(1)) if mt else ""
            if not title or not PRACTICE_RE.search(title):
                continue
            job = {
                "titulo": title,
                "empresa": empresa,
                "ubicacion": default_loc,
                "url": url,
                "fecha_publicacion": "Reciente",
                "fuente": f"Portal corporativo {empresa} (Pandapé)",
            }
            desc = extract_page_description(r.text, job=job)
            if desc:
                job["descripcion_fuente"] = desc
            loc_final = str(job.get("ubicacion") or "")
            if not LOCAL_LOCATION_RE.search(loc_final):
                job["search_scope"] = "COLOMBIA"
            results.append(job)
        except Exception:
            continue
    return results

def scrape_workday_portal(portal):
    """Prácticas publicadas directamente en el portal Workday de una empresa (filtradas para Colombia/Medellín).

    Para agregar empresas, edita portales_workday.json: la dirección de su
    portal tiene la forma https://<tenant>.<servidor>.myworkdayjobs.com/<sitio>.
    """
    base = f"https://{portal['tenant']}.{portal['servidor']}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{portal['tenant']}/{portal['sitio']}"
    headers = {**HEADERS, "Accept": "application/json", "Content-Type": "application/json"}
    rutas = {}
    for termino in WORKDAY_BUSQUEDAS:
        try:
            r = requests.post(f"{api}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": termino},
                              headers=headers, timeout=8)
            postings = r.json().get("jobPostings", []) if r.status_code == 200 else []
        except (requests.RequestException, ValueError):
            postings = []
        for posting in postings:
            title = posting.get("title", "")
            loc_preview = str(posting.get("locationsText") or "")
            if not PRACTICE_RE.search(title):
                continue
            # Si Workday ya muestra una ciudad claramente fuera de Colombia, omitir descarga del detalle.
            if loc_preview and not (
                LOCAL_LOCATION_RE.search(loc_preview)
                or "colombia" in loc_preview.lower()
                or "bogot" in loc_preview.lower()
                or "cali" in loc_preview.lower()
                or "barranquilla" in loc_preview.lower()
                or "locations" in loc_preview.lower()
                or "remote" in loc_preview.lower()
                or "latam" in loc_preview.lower()
            ):
                continue
            rutas[posting["externalPath"]] = posting
        time.sleep(0.2)
    results = []
    for ruta, posting in list(rutas.items())[:15]:
        try:
            info = requests.get(f"{api}{ruta}", headers=headers, timeout=8).json().get("jobPostingInfo", {})
        except (requests.RequestException, ValueError):
            continue
        ubicacion = info.get("location") or posting.get("locationsText") or ""
        if not (LOCAL_LOCATION_RE.search(ubicacion) or "colombia" in ubicacion.lower()):
            continue
        modalidad = {"Remote": "Remoto", "Hybrid": "Híbrido", "On-site": "Presencial"}.get(info.get("remoteType", ""), "")
        results.append({
            "titulo": posting.get("title", "").strip(),
            "empresa": portal["empresa"],
            "ubicacion": f"{ubicacion} · {modalidad.lower()}" if modalidad in ("Remoto", "Híbrido") else ubicacion,
            "modalidad": modalidad,
            "url": info.get("externalUrl") or f"{base}/{portal['sitio']}{ruta}",
            "fecha_publicacion": info.get("startDate") or "Reciente",
            "fecha_cierre_iso": info.get("endDate", ""),
            "fuente": f"Portal corporativo {portal['empresa']} (Workday)",
            "descripcion_fuente": html_to_text(info.get("jobDescription", ""))[:2500],
            "search_scope": "LOCAL" if LOCAL_LOCATION_RE.search(ubicacion) else "COLOMBIA",
        })
        time.sleep(0.2)
    return results

def scrape_web_query(query, search_scope="LOCAL"):
    """Busca resultados web públicos en Antioquia y Colombia."""
    if search_scope == "WORLDWIDE":
        return []
    suffix = {
        "LOCAL": " Medellín Antioquia empleo práctica",
        "COLOMBIA": " Colombia práctica remota híbrida",
    }.get(search_scope, " Colombia práctica remota híbrida")
    try:
        results = []
        for link, title, snippet in buscar_web(query + suffix):
            evidence = f"{title} {snippet}"
            if not PRACTICE_RE.search(evidence):
                continue
            if title and link.startswith("http"):
                company_match = re.search(r'"([^"]+)"', query)
                job = {
                    "titulo": title,
                    "empresa": company_match.group(1) if company_match else "Por identificar",
                    "ubicacion": (
                        "Colombia (ciudad por confirmar)" if search_scope == "COLOMBIA"
                        else "Medellín / Antioquia (resultado web; confirmar ubicación)"
                    ),
                    "url": link,
                    "fecha_publicacion": "Resultado web; verificar vigencia",
                    "fuente": f"Búsqueda web · {urlparse(link).netloc}",
                    "resumen_fuente": snippet
                }
                if search_scope == "COLOMBIA":
                    job["search_scope"] = "COLOMBIA"
                    job["alcance_geografico"] = "Oferta nacional; confirmar ciudad y modalidad"
                results.append(job)
        return results
    except Exception:
        return []

def classify_and_score_job(job, config_ramas):
    """Calcula el Score de Afinidad con el Pénsum UNAL con priorización y filtrado de roles no técnicos."""
    if job.get("titulo"):
        job["titulo"] = re.sub(r"\s+", " ", str(job["titulo"])).strip()
    if job.get("empresa"):
        job["empresa"] = re.sub(r"\s+", " ", str(job["empresa"])).strip()
    validate_and_fix_city_coherence(job)
    title_lower = job.get("titulo", "").lower()
    company_lower = job.get("empresa", "").lower()
    # El "perfil sugerido" que arma este bot ("Ingeniería Física, ... o afines")
    # no viene del aviso: si se volviera a leer, toda vacante quedaría marcada
    # como afín a Física en la corrida siguiente. Se descarta y se recalcula.
    if job.get("_perfil_generado") or PERFIL_GENERADO_RE.match(str(job.get("perfil") or "")):
        job["perfil"] = ""
    job.pop("_perfil_generado", None)
    perfil_lower = str(job.get("perfil") or "").lower()
    # La misión/tareas generadas desde plantillas en corridas anteriores no
    # deben volver a puntuar como si vinieran del aviso.
    mision_lower = "" if job.get("_mision_generada") else str(job.get("mision", "")).lower()
    tareas = "" if job.get("_tareas_generadas") else str(job.get("tareas", "")).lower()
    resumen = str(job.get("resumen_fuente", "")).lower()
    descripcion = str(job.get("descripcion_fuente", "")).lower()
    tipo_empleo = str(job.get("tipo_empleo", "")).lower()
    text_to_analyze = f"{title_lower} {company_lower} {perfil_lower} {mision_lower} {tareas} {resumen} {descripcion} {tipo_empleo}"
    career_text = f"{title_lower} {perfil_lower} {mision_lower} {tareas} {resumen} {descripcion}"
    es_curada = bool(job.get("curada"))

    # Descartar vacantes ya cerradas ("No se aceptan solicitudes", "Oferta cerrada", etc.)
    estado_texto = f"{job.get('estado_vigencia', '')} {job.get('fecha_publicacion', '')} {resumen} {descripcion}"
    if not es_curada and CLOSED_PAGE_RE.search(estado_texto):
        return None

    # Descartar roles no técnicos, Senior/+2 años, exclusivos SENA/técnico u orientados a otras carreras
    if not es_curada and title_is_out_of_profile(
        job.get("titulo", ""),
        f"{perfil_lower} {mision_lower} {resumen} {descripcion}",
        company=job.get("empresa", ""),
        url=job.get("url"),
    ):
        return None

    # Lista blanca positiva obligatoria: nivel universitario/profesional + al menos 1 señal técnica fuerte
    if not es_curada and not has_university_and_technical_whitelist(
        job.get("titulo", ""),
        descripcion=f"{mision_lower} {descripcion}",
        perfil=perfil_lower,
        resumen=resumen,
        tipo_empleo=tipo_empleo,
    ):
        return None

    # Detección de programas especiales (con límites de palabra para evitar falsos positivos como 'systems' -> 'stem')
    programa_genero = bool(TERMINOS_MUJERES_RE.search(text_to_analyze))
    convocatoria_exclusiva_mujeres = bool(CONVOCATORIA_MUJERES_RE.search(text_to_analyze))
    es_exclusiva_fisica = mentions_physics_science(job.get("titulo", ""), text_to_analyze)

    # Descartar avisos con más de MAX_DIAS_PUBLICACION días (30 días) en formato ISO o relativo/mes.
    pub_iso = str(job.get("fecha_publicacion", "")).strip()
    if not es_curada and is_publication_stale(pub_iso, max_days=MAX_DIAS_PUBLICACION):
        return None

    # La antigüedad de publicación no revela la fecha límite de postulación.
    # Solo indicar cierre inminente cuando el rastreador obtenga una fecha explícita.
    es_cierre_inminente = False
    fecha_cierre = job.get("fecha_cierre_iso", "")
    if fecha_cierre:
        try:
            dias_para_cierre = (datetime.fromisoformat(fecha_cierre).date() - datetime.now().date()).days
            if dias_para_cierre < 0:
                return None
            es_cierre_inminente = 0 <= dias_para_cierre <= 5
        except ValueError:
            pass

    # La descripción completa menciona "prácticas" en otros sentidos (buenas
    # prácticas, prácticas de desarrollo); solo cuentan título, tipo de empleo
    # y los campos cortos que entrega la fuente.
    es_practica = bool(PRACTICE_RE.search(f"{title_lower} {tipo_empleo}")) or bool(
        PRACTICE_RE.search(f"{perfil_lower} {mision_lower} {resumen}")
        and not re.search(r"buenas\s+pr[aá]cticas", f"{mision_lower} {resumen}")
    )
    # El portal es de prácticas: los empleos regulares no se publican.
    if not es_curada and not es_practica:
        return None

    total_score = 0
    if es_exclusiva_fisica:
        total_score += 85

    ramas_coincidentes = []
    carreras_detectadas = []
    max_rama_score = 0
    mision_especifica = ""
    tareas_especificas = ""

    for rama_key, data in config_ramas.get("ramas", {}).items():
        if rama_key == "mujeres_stem":
            continue

        kw_hits = 0
        title_hits = 0
        palabras = data.get("palabras_clave", [])
        carreras = data.get("carreras_mencionadas", [])
        carreras_afines_candidatas = [
            carrera for carrera in carreras
            if career_is_requested_as_related(carrera, career_text)
        ]
        carreras_afines_unicas = {
            normalize_match_text(carrera): carrera for carrera in carreras_afines_candidatas
        }
        carreras_afines = [
            carrera for normalized, carrera in carreras_afines_unicas.items()
            if not any(
                normalized != otra and normalized in otra
                for otra in carreras_afines_unicas
            )
        ]
        for c_af in carreras_afines:
            if c_af.title() not in carreras_detectadas:
                carreras_detectadas.append(c_af.title())
        palabras_carrera_afines = {
            normalize_match_text(palabra)
            for palabra in data.get("palabras_clave_carreras_afines", [])
        }
        for p in palabras:
            palabra_normalizada = normalize_match_text(p)
            # Las menciones de una carrera se puntúan solo mediante la regla explícita de "afines".
            if palabra_normalizada in palabras_carrera_afines and not carreras_afines:
                continue
            if matches_keyword(p, text_to_analyze):
                kw_hits += 1
                if matches_keyword(p, title_lower):
                    title_hits += 1
        kw_hits += len(carreras_afines)

        # Una coincidencia técnica o una carrera espejo con "afines" activa la rama.
        # Las coincidencias en el título del cargo pesan triple para que menciones
        # secundarias de "datos/indicadores" en la descripción no desplacen la rama real.
        if kw_hits > 0:
            score = (kw_hits * 3) + (title_hits * 9)
            empresas_ref = [e.lower() for e in data.get("empresas_referencia", [])]
            for e in empresas_ref:
                if e in company_lower:
                    score += 4

            bonus = data.get("prioridad_bonus", 20)
            score += bonus
            ramas_coincidentes.append({
                "clave": rama_key,
                "nombre": data["nombre"],
                "color": data["color"],
                "score": score
            })
            if score > max_rama_score:
                max_rama_score = score
                mision_especifica = data.get("mision_tipica", "")
                tareas_especificas = data.get("actividades_clave", "")

    total_score += max_rama_score
    ramas_coincidentes.sort(key=lambda x: x["score"], reverse=True)

    # Sin ninguna rama técnica ni mención de física, solo se conserva si pide explícitamente
    # una carrera universitaria de ingeniería (evita tarjetas vacías sin rama ni perfil).
    titulo = job.get("titulo", "")
    titulo_tecnico = bool(
        CARRERA_AFIN_RE.search(titulo)
        or AREA_TECNICA_RE.search(titulo)
        or POSITIVE_TECH_WHITELIST_RE.search(normalize_match_text(titulo))
    )
    if not es_curada and not es_exclusiva_fisica:
        if not ramas_coincidentes and not re.search(r"\b(?:ingenier[ií]a|engineering)\b", f"{titulo} {descripcion}", re.IGNORECASE):
            return None
        if not titulo_tecnico:
            if not ramas_coincidentes or not title_is_generic_program(titulo):
                return None

    es_empresa_objetivo = company_is_target(job.get("empresa", ""))
    if es_empresa_objetivo:
        total_score += 15

    if not ramas_coincidentes:
        ramas_coincidentes.append({
            "clave": "general",
            "nombre": "Ingeniería General / Operaciones",
            "color": "#64748b",
            "score": 5
        })
        afinidad = "General"
        mision_especifica = f"Apoyo en el área de ingeniería y operaciones técnicas en {job.get('empresa', 'la compañía')}."
        tareas_especificas = "Seguimiento de indicadores técnicos, soporte en optimización de procesos y documentación técnica de proyectos."
    elif es_exclusiva_fisica:
        afinidad = "Afinidad con Física"
    elif max_rama_score >= 50:
        afinidad = "Alta Afinidad Pénsum"
    else:
        afinidad = "Afinidad Media"

    # Extraer compensación desde la descripción si la fuente no la entregó en un campo separado
    if not job.get("compensacion"):
        sal_extracted = extract_salary_from_text(f"{job.get('descripcion_fuente', '')} {job.get('resumen_fuente', '')} {job.get('mision', '')}")
        if sal_extracted:
            job["compensacion"] = sal_extracted

    # Bonificación especial si es convocatoria verificada de alto impacto
    if job.get("compensacion"):
        total_score += 35

    # Priorización geográfica: Medellín / Valle de Aburrá (+25) > Remoto/Híbrido Colombia (+15) > Otras ciudades CO
    ubic_str = str(job.get("ubicacion") or "")
    if LOCAL_LOCATION_RE.search(ubic_str):
        total_score += 25
    elif REMOTE_MODALITY_RE.search(f"{ubic_str} {job.get('modalidad', '')} {resumen} {descripcion}"):
        total_score += 15

    # Alertas por requisitos de inglés B2+/C1 conversacional obligatorio o certificaciones pagas (ej. AZ-900, FinOps)
    alert_info = detect_requirement_alerts(job.get("titulo", ""), f"{perfil_lower} {mision_lower} {resumen} {descripcion}")
    job["alerta_ingles_alto"] = alert_info["alerta_ingles_alto"]
    job["alerta_certificacion_paga"] = alert_info["alerta_certificacion_paga"]
    job["alertas_requisitos"] = alert_info["alertas_requisitos"]
    if alert_info["alerta_ingles_alto"]:
        total_score = max(1, total_score - 10)
    if alert_info["alerta_certificacion_paga"]:
        total_score = max(1, total_score - 10)

    # Si la fuente no entregó perfil de carreras pero se detectaron carreras afines explícitas en el texto, mostrarlas
    if not job.get("perfil") and carreras_detectadas:
        job["perfil"] = "Ingeniería Física, " + ", ".join(carreras_detectadas[:4]) + " o afines"
        job["_perfil_generado"] = True

    job["ramas"] = ramas_coincidentes
    job["rama_principal"] = ramas_coincidentes[0]["nombre"]
    job["color_principal"] = ramas_coincidentes[0]["color"]
    job["clave_principal"] = ramas_coincidentes[0]["clave"]
    job["afinidad"] = afinidad
    job["es_exclusiva_fisica"] = es_exclusiva_fisica
    job["programa_inclusion_genero"] = programa_genero
    job["convocatoria_exclusiva_mujeres"] = convocatoria_exclusiva_mujeres
    job["es_cierre_inminente"] = es_cierre_inminente
    job["es_practica"] = es_practica
    job["score_pensum"] = total_score
    job["empresa_objetivo"] = es_empresa_objetivo
    mision_fuente = "" if job.get("_mision_generada") else job.get("mision")
    descripcion_corta = str(job.get("descripcion_fuente", ""))[:400]
    if mision_fuente or job.get("resumen_fuente") or descripcion_corta:
        job["mision"] = mision_fuente or job.get("resumen_fuente") or descripcion_corta
        job.pop("_mision_generada", None)
    else:
        job["mision"] = mision_especifica or f"Desarrollo de proyectos técnicos y operativos en {job.get('empresa', 'la empresa')}."
        job["_mision_generada"] = True
    if not job.get("tareas") or job.get("_tareas_generadas"):
        job["tareas"] = tareas_especificas if tareas_especificas else "Apoyo en mediciones, modelado técnico, análisis de datos y reporte de resultados."
        job["_tareas_generadas"] = True
    if job.get("resumen_fuente") and not job.get("tareas"):
        job["tareas"] = "Resumen de búsqueda web. Abre la publicación original para confirmar funciones, requisitos y vigencia."

    return job

DESCRIPTION_ANCHOR_RE = re.compile(
    r"Descripci[oó]n de la oferta|Descripci[oó]n del cargo|Descripci[oó]n general|Job description|"
    r"Acerca del empleo|Funciones del cargo|Responsabilidades",
    re.IGNORECASE,
)

SALARY_TEXT_RE = re.compile(
    r"(?:\b(?:apoyo\s+de\s+sostenimiento|auxilio\s+(?:de\s+pr[aá]ctica|econ[oó]mico|salarial)|salario|remuneraci[oó]n|compensaci[oó]n)\s*(?:de|:)?\s*)?"
    r"(\$\s*1[.,]\d{3}[.,]\d{3}|\$\s*2[.,]\d{3}[.,]\d{3}|\$\s*3[.,]\d{3}[.,]\d{3}|"
    r"\b(?:75\s*%|100\s*%|1(?:\.\d)?)\s*(?:del\s+)?S\.?M\.?M?\.?L\.?V\.?\b)",
    re.IGNORECASE,
)

def extract_salary_from_text(text):
    """Extrae menciones explícitas de salario o apoyo de sostenimiento en COP / SMMLV."""
    if not text:
        return ""
    m = SALARY_TEXT_RE.search(text)
    if not m:
        return ""
    val = re.sub(r"\s+", " ", m.group(1)).strip()
    if val.startswith("$") and "cop" not in val.lower():
        return f"{val} COP"
    return val.upper()

def extract_page_description(page_html, job=None):
    """Texto del aviso y metadatos (salario, fecha de publicación, cierre y modalidad) desde JSON-LD JobPosting."""
    desc_found = ""
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page_html, re.DOTALL):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                if item.get("description") and not desc_found:
                    desc_found = html_to_text(str(item["description"]))[:2500]
                if job is not None:
                    date_posted = str(item.get("datePosted") or "").split("T")[0].strip()
                    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_posted) and job.get("fecha_publicacion") in (None, "", "Reciente"):
                        job["fecha_publicacion"] = date_posted
                    valid_through = str(item.get("validThrough") or "").split("T")[0].strip()
                    if re.match(r"^\d{4}-\d{2}-\d{2}$", valid_through) and not job.get("fecha_cierre_iso"):
                        job["fecha_cierre_iso"] = valid_through
                    if not job.get("compensacion"):
                        base_sal = item.get("baseSalary") or item.get("estimatedSalary")
                        if isinstance(base_sal, dict):
                            val_obj = base_sal.get("value")
                            num = val_obj.get("value") or val_obj.get("minValue") if isinstance(val_obj, dict) else val_obj
                            try:
                                num_f = float(num)
                                if 500_000 <= num_f <= 15_000_000:
                                    job["compensacion"] = f"${num_f:,.0f} COP".replace(",", ".")
                            except (TypeError, ValueError):
                                pass
                    if str(item.get("jobLocationType") or "").upper() == "TELECOMMUTE" and not job.get("modalidad"):
                        job["modalidad"] = "Remoto"
                    raw_loc = item.get("jobLocation")
                    loc_items = raw_loc if isinstance(raw_loc, list) else ([raw_loc] if isinstance(raw_loc, dict) else [])
                    for li in loc_items:
                        addr = li.get("address") if isinstance(li, dict) else None
                        if isinstance(addr, dict):
                            parts = [
                                str(addr.get(k) or "").strip()
                                for k in ("addressLocality", "addressRegion")
                                if str(addr.get(k) or "").strip()
                            ]
                            if parts:
                                resolved_loc = ", ".join(dict.fromkeys(parts))
                                cur_loc = str(job.get("ubicacion") or "").strip().lower()
                                if not cur_loc or cur_loc in ("colombia", "ubicación por confirmar", "ubicacion por confirmar") or (
                                    "pandapé" in str(job.get("fuente") or "").lower()
                                ):
                                    job["ubicacion"] = resolved_loc
                                break
    if not desc_found:
        anchor = DESCRIPTION_ANCHOR_RE.search(page_html)
        if anchor:
            desc_found = html_to_text(page_html[anchor.start():anchor.start() + 6000])[:2500]
    if job is not None and not job.get("compensacion"):
        sal_txt = extract_salary_from_text(desc_found or html_to_text(page_html[:12000]))
        if sal_txt:
            job["compensacion"] = sal_txt
    return desc_found

CLOSED_PAGE_RE = re.compile(
    r"esta\s+oferta\s+ya\s+no\s+est[aá]\s+disponible|"
    r"la\s+oferta\s+que\s+buscas\s+ya\s+no\s+est[aá]\s+disponible|"
    r"oferta\s+(?:caducada|vencida|expirada|cerrada|finalizada|no\s+disponible)|"
    r"la\s+vacante\s+ha\s+finalizado|"
    r"esta\s+vacante\s+(?:no\s+recibe\s+m[aá]s\s+aplicaciones|ya\s+no\s+est[aá]\s+disponible|fue\s+cerrada|est[aá]\s+cerrada)|"
    r"vacante\s+(?:cerrada|finalizada|expirada|vencida|cubierta|inactiva)|"
    r"convocatoria\s+(?:cerrada|finalizada|vencida)|"
    r"inscripciones\s+cerradas|"
    r"(?:ya\s+)?no\s+se\s+aceptan\s+(?:solicitudes|postulaciones|aplicaciones)|"
    r"p[aá]gina\s+no\s+encontrada|"
    r"no\s+longer\s+accepting\s+applications|"
    r"this\s+(?:job|position|vacancy)\s+is\s+no\s+longer\s+available|"
    r"position\s+has\s+been\s+filled|"
    r"job\s+(?:has\s+expired|is\s+closed)",
    re.IGNORECASE,
)

def _fecha_cierre_vencida(fecha_iso):
    fecha_txt = str(fecha_iso or "").split("T")[0].strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_txt):
        return False
    try:
        return datetime.fromisoformat(fecha_txt).date() < datetime.now().date()
    except ValueError:
        return False

def verify_magneto_job(job):
    """Verifica el estado real de una vacante de Magneto365 mediante su API pública de detalle.

    La página HTML de Magneto365 suele devolver HTTP 200 (o timeout) incluso cuando la vacante
    ya cambió a status 'expired' o 'covered'. La API /jobs/v1/public/jobs/{slug} entrega el
    estado exacto ('published' vs 'expired'/'covered'/'closed') y las fechas reales.
    """
    url = str(job.get("url") or "").strip()
    slug = urlparse(url).path.rstrip("/").split("/")[-1]
    if not slug:
        return False
    api_url = f"https://api.magneto365.com/jobs/v1/public/jobs/{slug}"
    headers = {
        "User-Agent": HEADERS["User-Agent"],
        "Origin": "https://www.magneto365.com",
        "Referer": "https://www.magneto365.com/",
        "Accept": "application/json, text/plain, */*",
    }
    try:
        r = requests.get(api_url, headers=headers, timeout=8)
        if r.status_code in (404, 410):
            return False
        if r.status_code != 200:
            return bool(job.get("encontrada_ultima_corrida"))
        data = r.json()
        status = str(data.get("status") or "").strip().lower()
        if status != "published":
            return False
        unpub = str(data.get("unpublishDate") or "").split("T")[0].strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", unpub) and unpub <= datetime.now().date().isoformat():
            return False
        exp = str(data.get("expirationDate") or "").split("T")[0].strip()
        if _fecha_cierre_vencida(exp):
            return False
        if re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
            job["fecha_cierre_iso"] = exp
        pub = str(data.get("publishDate") or "").split("T")[0].strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", pub) and job.get("fecha_publicacion") in (None, "", "Reciente", "Ver fecha en el aviso"):
            job["fecha_publicacion"] = pub
        if not job.get("compensacion") and (data.get("salary") or 0) > 0:
            job["compensacion"] = f"${data['salary']:,.0f} COP".replace(",", ".")
        if not job.get("descripcion_fuente") and data.get("description"):
            job["descripcion_fuente"] = html_to_text(data["description"])[:2500]
        job["estado_vigencia"] = "Aviso abierto en Magneto365 al momento del rastreo"
        return True
    except Exception:
        return bool(job.get("encontrada_ultima_corrida"))

def verify_job_url(job):
    """Confirma que el aviso sigue abierto (sin cierre, redirección a listado ni fecha vencida) y lee su descripción."""
    url = job.get("url", "")
    if not url or not url.startswith("http"):
        return False
    if _fecha_cierre_vencida(job.get("fecha_cierre_iso")):
        return False
    url_lower = url.lower()
    if "linkedin.com" in url_lower:
        return enrich_linkedin_job(job)
    if "magneto365.com" in url_lower:
        return verify_magneto_job(job)
    # Si la oferta proviene de una API corporativa en vivo en esta misma corrida y ya tiene su descripción completa,
    # no requiere descargar el HTML otra vez.
    if (
        job.get("encontrada_ultima_corrida")
        and job.get("descripcion_fuente")
        and any(dom in url_lower for dom in ("myworkdayjobs.com", "getonbrd.com", "psiquantum.com", "greenhouse.io", "smartrecruiters.com", "pandape.computrabajo.com"))
    ):
        job["estado_vigencia"] = "Aviso abierto al momento del rastreo"
        return True
    try:
        r = requests.get(url, headers=HEADERS, timeout=8, allow_redirects=True)
        if r.status_code in (404, 410):
            return False
        if r.status_code >= 400:
            return bool(job.get("encontrada_ultima_corrida"))
        final_lower = (r.url or "").lower()
        # Computrabajo redirige ofertas cerradas con HTTP 301 -> 200 a un listado genérico (/trabajo-de-...#ID)
        if "computrabajo.com" in url_lower and "/ofertas-de-trabajo/oferta-de-trabajo" in url_lower:
            if "/ofertas-de-trabajo/oferta-de-trabajo" not in final_lower:
                return False
        # ElEmpleo redirige ofertas cerradas con HTTP 200 a /co/ofertas-empleo/?__not_found__=1
        if "elempleo.com" in url_lower:
            if "__not_found__" in final_lower:
                return False
            if "/ofertas-trabajo/" in url_lower and "/ofertas-trabajo/" not in final_lower:
                return False
        # FirstJob redirige ofertas cerradas fuera de /oferta/
        if "firstjob.me" in url_lower and "/oferta/" in url_lower and "/oferta/" not in final_lower:
            return False
        txt_plain = html_to_text(r.text)
        if CLOSED_PAGE_RE.search(txt_plain):
            return False
        if not job.get("curada"):
            descripcion = extract_page_description(r.text, job=job)
            if descripcion and not job.get("descripcion_fuente"):
                job["descripcion_fuente"] = descripcion
        else:
            extract_page_description(r.text, job=job)
        validate_and_fix_city_coherence(job)
        if _fecha_cierre_vencida(job.get("fecha_cierre_iso")):
            return False
        job["estado_vigencia"] = "Aviso abierto al momento del rastreo"
        return True
    except Exception:
        return bool(job.get("encontrada_ultima_corrida"))

def is_in_target_location(job):
    """Cualquier ciudad de Colombia: prioridad Antioquia y Remoto/Híbrido Colombia;
    fuera de Antioquia presencial únicamente si es un rol técnico universitario fuerte."""
    validate_and_fix_city_coherence(job)
    location = str(job.get("ubicacion", ""))
    alcance = str(job.get("alcance_geografico", ""))
    loc_norm = normalize_match_text(location)
    if (
        job.get("search_scope") == "WORLDWIDE"
        or "remoto internacional" in loc_norm
        or "internacional" in alcance.lower()
        or NON_COLOMBIA_LOCATION_RE.search(loc_norm)
    ):
        return False
    if LOCAL_LOCATION_RE.search(location):
        return True

    # FirstJob no proporciona modalidad en la tarjeta rastreada; no confiar en el
    # antiguo valor genérico "Colombia / Remoto" que se asignaba a todos sus avisos.
    if job.get("fuente") == "FirstJob" and location.strip().lower() == "colombia / remoto":
        return False

    details = " ".join(str(job.get(key, "")) for key in (
        "titulo", "ubicacion", "modalidad", "perfil", "resumen_fuente", "descripcion_fuente"
    ))
    if not job.get("_mision_generada"):
        details += " " + str(job.get("mision", ""))
    if REMOTE_MODALITY_RE.search(details):
        job["alcance_geografico"] = "Fuera de Antioquia; remoto o híbrido según el aviso"
        if not re.search(r"remoto|h[ií]brid", location, re.IGNORECASE):
            job["ubicacion"] = f"{location} · remoto o híbrido (confirmar en el aviso)"
        return True

    # Fuera de Antioquia presencial: aceptar solo dentro de Colombia si es rol técnico universitario
    # núcleo de Ingeniería Física / Metrología / Instrumentación / Automatización / Mantenimiento / Energía / Minería / Petróleo.
    is_colombia_city = (
        "colombia" in loc_norm
        or any(re.search(r"\b" + re.escape(slug_city) + r"\b", loc_norm) for slug_city, _ in NON_ANTIOQUIA_CO_CITIES)
    )
    title_norm = normalize_match_text(job.get("titulo", ""))
    if (
        is_colombia_city
        and is_strong_technical_university_role(job)
        and CORE_NATIONAL_TECH_RE.search(title_norm)
    ):
        job["alcance_geografico"] = "Fuera de Antioquia (Colombia); rol técnico universitario fuerte"
        return True
    return False

def needs_detail_before_location(job):
    """Avisos de LinkedIn fuera de Antioquia: la modalidad solo aparece en la descripción."""
    return "linkedin.com" in job.get("url", "").lower() and not LOCAL_LOCATION_RE.search(str(job.get("ubicacion", "")))

def filter_verified_jobs(jobs, max_workers=10):
    """Verifica enlaces en paralelo separando LinkedIn de los demás portales para no bloquear hilos."""
    in_profile = [
        job for job in jobs
        if job.get("curada") or not title_is_out_of_profile(
            job.get("titulo", ""),
            job.get("descripcion_fuente"),
            company=job.get("empresa", ""),
            url=job.get("url"),
        )
    ]
    print(f"[*] Perfil: {len(in_profile)} de {len(jobs)} ofertas con título afín (descartadas {len(jobs) - len(in_profile)})")
    candidates = [job for job in in_profile if needs_detail_before_location(job) or is_in_target_location(job)]
    print(f"[*] Cobertura geográfica preliminar: {len(candidates)} candidatas (descartadas {len(in_profile) - len(candidates)})")
    print(f"[*] Verificando enlaces y leyendo descripciones de {len(candidates)} vacantes...")

    linkedin_candidates = [j for j in candidates if "linkedin.com" in j.get("url", "").lower()]
    other_candidates = [j for j in candidates if "linkedin.com" not in j.get("url", "").lower()]

    opened = []
    if other_candidates:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            other_results = list(executor.map(verify_job_url, other_candidates))
        opened.extend(j for j, ok in zip(other_candidates, other_results) if ok)

    if linkedin_candidates:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            li_results = list(executor.map(verify_job_url, linkedin_candidates))
        opened.extend(j for j, ok in zip(linkedin_candidates, li_results) if ok)

    verified = [j for j in opened if is_in_target_location(j)]
    print(f" [✓] Enlaces abiertos: {len(opened)} (descartadas {len(candidates) - len(opened)}); "
          f"en Antioquia o remotas/híbridas: {len(verified)}")
    if LINKEDIN_STATS:
        print(f"     LinkedIn: {dict(LINKEDIN_STATS)}")
    return verified

def export_csv(vacantes):
    """Exporta las vacantes ordenadas a CSV para Excel"""
    fieldnames = ["titulo", "empresa", "ubicacion", "rama_principal", "afinidad", "score_pensum", "es_exclusiva_fisica", "programa_inclusion_genero", "convocatoria_exclusiva_mujeres", "es_cierre_inminente", "es_practica", "compensacion", "alertas_requisitos", "perfil", "mision", "tareas", "fecha_publicacion", "fuente", "url"]
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for v in vacantes:
            alertas = v.get("alertas_requisitos") or []
            row = {
                "titulo": v["titulo"],
                "empresa": v["empresa"],
                "ubicacion": v["ubicacion"],
                "rama_principal": v["rama_principal"],
                "afinidad": v["afinidad"],
                "score_pensum": v.get("score_pensum", 0),
                "es_exclusiva_fisica": v.get("es_exclusiva_fisica", False),
                "programa_inclusion_genero": v.get("programa_inclusion_genero", False),
                "convocatoria_exclusiva_mujeres": v.get("convocatoria_exclusiva_mujeres", False),
                "es_cierre_inminente": v.get("es_cierre_inminente", False),
                "es_practica": v.get("es_practica", False),
                "compensacion": v.get("compensacion", ""),
                "alertas_requisitos": " | ".join(alertas) if isinstance(alertas, list) else str(alertas),
                "perfil": v.get("perfil", ""),
                "mision": v.get("mision", ""),
                "tareas": v.get("tareas", ""),
                "fecha_publicacion": v["fecha_publicacion"],
                "fuente": v["fuente"],
                "url": v["url"]
            }
            writer.writerow({key: value.strip() if isinstance(value, str) else value for key, value in row.items()})
    print(f" [✓] Archivo Excel/CSV generado: {OUTPUT_CSV}")

def main():
    if "--render-only" in sys.argv:
        print("[*] Modo render-only: reclasificando, verificando y regenerando CSV/JSON desde vacantes_practicas.json...")
        config_ramas = load_json(CONFIG_RAMAS_PATH)
        today = datetime.now().date()
        vacantes = []
        seen_render_urls = set()
        for c in (load_json(CONVOCATORIAS_DESTACADAS_PATH) or []):
            if isinstance(c, dict) and c.get("url"):
                k = canonical_job_url(c.get("url"))
                if k and k not in seen_render_urls:
                    seen_render_urls.add(k)
                    vacantes.append({**c, "curada": True})
        for j in load_json(OUTPUT_JSON):
            k = canonical_job_url(j.get("url"))
            if k and k in seen_render_urls:
                continue
            if not j.get("curada") and not j.get("encontrada_ultima_corrida"):
                try:
                    last_seen = datetime.fromisoformat(j.get("ultima_deteccion", "")).date()
                    if (today - last_seen).days > DIAS_RETENCION_SIN_REAPARECER:
                        continue
                except ValueError:
                    pass
            if k:
                seen_render_urls.add(k)
            vacantes.append(j)
        verified = filter_verified_jobs(vacantes, max_workers=25)
        classified = []
        for j in verified:
            c = classify_and_score_job(j, config_ramas)
            if c:
                classified.append(c)
        classified = deduplicate_across_sources(classified)
        classified.sort(key=lambda x: x.get("score_pensum", 0), reverse=True)
        vacantes = sellar_registros(classified)
        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(vacantes, f, ensure_ascii=False, indent=2)
        export_csv(vacantes)
        return

    print(encabezado_bot("[PRÁCTICAS] BOT DE RASTREO DE PRÁCTICAS DE INGENIERÍA FÍSICA"))
    
    config_ramas = load_json(CONFIG_RAMAS_PATH)
    collected = {}
    crudos_por_fuente = Counter()

    def add_jobs(jobs, label):
        added = 0
        crudos_por_fuente[label.split(" '")[0].split(" ")[0]] += len(jobs or [])
        for job in jobs:
            key = canonical_job_url(job.get("url"))
            if key and key not in collected:
                collected[key] = job
                added += 1
        if jobs:
            print(f"    {label}: {len(jobs)} ofertas (+{added} nuevas)")
        return added

    # 1. Convocatorias destacadas curadas a mano: se publican sin filtro de perfil.
    convocatorias_destacadas = load_json(CONVOCATORIAS_DESTACADAS_PATH)
    if isinstance(convocatorias_destacadas, list):
        print(f"[*] Cargando {len(convocatorias_destacadas)} convocatorias verificadas (Magneto365, Jooble, Portales de Antioquia)...")
        add_jobs([{**c, "curada": True} for c in convocatorias_destacadas if c.get("url")], "Destacadas")

    # 1b. Convocatorias institucionales (Alcaldía, EPM, Bancolombia...) que las
    # universidades publican en sus páginas de prácticas y no llegan a los portales.
    fuentes_convocatorias = load_json(FUENTES_PATH)
    print(f"\n[*] Leyendo convocatorias institucionales en {len(fuentes_convocatorias or [])} páginas de prácticas...")
    add_jobs(scrape_convocatorias_institucionales(fuentes_convocatorias), "Convocatorias institucionales")

    target_companies = load_target_companies()

    # 2. Computrabajo Antioquia (2 páginas por búsqueda, en paralelo)
    computrabajo_queries = list(dict.fromkeys([
        # Base universitaria e ingeniería general
        "practicante universitario",
        "practicante ingenieria",
        "practicante ingenieria fisica",
        "practicante fisica",
        "estudiante en practica",
        "aprendiz universitario",
        "practica profesional",
        # Electrónica, Control, Automatización, Electromecánica, Energía y Telecom
        "practicante electronica",
        "practicante automatizacion",
        "practicante electromecanico",
        "practicante instrumentacion",
        "practicante metrologia",
        "practicante mecatronica",
        "practicante electrica",
        "practicante mecanica",
        "practicante mantenimiento",
        "practicante energia",
        "practicante energia solar",
        "practicante robotica",
        "practicante iot",
        "practicante embebidos",
        "practicante telecomunicaciones",
        # Datos, IA, RPA, Cloud, Software, Ciberseguridad y Finanzas Cuantitativas
        "practicante datos",
        "practicante analitica",
        "practicante power bi",
        "practicante rpa",
        "practicante data governance",
        "practicante software",
        "practicante desarrollo",
        "practicante python",
        "practicante cloud",
        "practicante inteligencia artificial",
        "practicante ciberseguridad",
        "practicante seguridad de la informacion",
        "practicante riesgos",
        "practicante actuaria",
        # Materiales, Biomédica, Procesos, Operaciones, Calidad, Confiabilidad y Nichos
        "practicante biomedica",
        "practicante materiales",
        "practicante laboratorio",
        "practicante quimica",
        "practicante procesos",
        "practicante operaciones",
        "practicante produccion",
        "practicante calidad",
        "practicante confiabilidad",
        "practicante proyectos",
        "practicante innovacion",
        "practicante mineria",
        "practicante ambiental",
        "practicante geofisica",
        "practicante acustica",
        "practicante industrial",
        "practicante sistemas",
        "practicante estadistica",
        "practicante matematicas",
    ]))
    print(f"\n[*] Rastreando Computrabajo Antioquia ({len(computrabajo_queries)} búsquedas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        for q_ct, jobs in zip(computrabajo_queries, executor.map(scrape_computrabajo_query, computrabajo_queries)):
            add_jobs(jobs, f"Computrabajo '{q_ct}'")

    computrabajo_nacional_queries = list(dict.fromkeys([
        "practicante ingenieria fisica",
        "practicante fisica",
        "practicante ciberseguridad",
        "practicante seguridad de la informacion",
        "practicante remoto",
        "practicante hibrido",
        "practicante datos remoto",
        "practicante ciencia de datos",
        "practicante analitica",
        "practicante inteligencia artificial",
        "practicante software remoto",
        "practicante cloud",
        "practicante power bi",
        "practicante rpa",
        "practicante riesgos",
        "practicante actuaria",
        "practicante automatizacion remoto",
        "practicante electronica",
        "practicante biomedica",
        "practicante energia solar",
        "practicante mineria",
        "practicante petroleo",
    ]))
    print(f"\n[*] Rastreando Computrabajo Colombia Remoto/Híbrido ({len(computrabajo_nacional_queries)} búsquedas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        ct_nac_futs = [executor.submit(scrape_computrabajo_query, q, 2, "nacional") for q in computrabajo_nacional_queries]
        for q_ct, fut in zip(computrabajo_nacional_queries, ct_nac_futs):
            add_jobs(fut.result(), f"Computrabajo Nacional '{q_ct}'")

    # 3. Magneto365 (API pública): búsquedas dedicadas a Antioquia, Medellín y municipios del
    # Valle de Aburrá + Oriente + todas las ramas de Ingeniería Física para no perder cupos con Bogotá.
    magneto_queries = list(dict.fromkeys([
        # Cobertura regional 100% Antioquia y municipios industriales
        "practicante antioquia",
        "practicante ingenieria antioquia",
        "practicante datos antioquia",
        "practicante automatizacion antioquia",
        "practicante mantenimiento antioquia",
        "practicante energia antioquia",
        "practicante calidad antioquia",
        "practicante procesos antioquia",
        "practicante operaciones antioquia",
        "practicante mineria antioquia",
        "practicante universitario medellin",
        "practicante ingenieria medellin",
        "practicante datos medellin",
        "practicante analitica medellin",
        "practicante power bi medellin",
        "practicante inteligencia artificial medellin",
        "practicante cloud medellin",
        "practicante ciberseguridad medellin",
        "practicante sistemas medellin",
        "practicante software medellin",
        "practicante electronica medellin",
        "practicante electrica medellin",
        "practicante automatizacion medellin",
        "practicante mecatronica medellin",
        "practicante mecanica medellin",
        "practicante mantenimiento medellin",
        "practicante procesos medellin",
        "practicante operaciones medellin",
        "practicante calidad medellin",
        "practicante energia medellin",
        "practicante biomedica medellin",
        "practicante fisica medellin",
        "practicante materiales medellin",
        "practicante laboratorio medellin",
        "practicante proyectos medellin",
        "practicante innovacion medellin",
        "practicante investigacion medellin",
        "practicante telecomunicaciones medellin",
        "practicante iot medellin",
        "practicante robotica medellin",
        "practicante riesgos medellin",
        "practicante actuaria medellin",
        "practicante ambiental medellin",
        "practicante 2027 medellin",
        "practicante envigado",
        "practicante itagui",
        "practicante sabaneta",
        "practicante rionegro",
        "practicante bello",
        "practicante copacabana",
        "practicante guarne",
        "practicante la estrella",
        "practicante girardota",
        "practicante caldas antioquia",
        # Especialidades y pilares de Ingeniería Física (Colombia + Remoto/Híbrido)
        "practicante ingenieria fisica",
        "practicante fisica",
        "practicante ciberseguridad",
        "practicante seguridad de la informacion",
        "practicante datos maestros",
        "practicante gobierno de datos",
        "practicante rpa",
        "practicante confiabilidad",
        "practicante electronica",
        "practicante automatizacion plc scada",
        "practicante instrumentacion",
        "practicante metrologia",
        "practicante iot",
        "practicante biomedica",
        "practicante energia solar",
        "practicante telecomunicaciones",
        "practicante simulacion",
        "practicante modelado cuantitativo",
        "practicante riesgos datos",
        "practicante desarrollo software python",
        "practicante energia",
        "practicante robotica",
        "practicante mineria",
        "practicante petroleo",
        "practicante procesos ingenieria",
        "practicante proyectos ingenieria",
        "practicante actuaria",
        "practicante riesgos cuantitativos",
        "practicante acustica vibraciones",
        "practicante vigilancia tecnologica patentes",
        "practicante datos",
        "practicante analitica",
        "aprendiz universitario",
        "semillero",
        "trainee ingenieria",
        "pasantia ingenieria",
        "practicas universitarias 2027-1",
    ]))
    print(f"\n[*] Rastreando Magneto365 en tiempo real ({len(magneto_queries)} búsquedas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        for q_mag, jobs in zip(magneto_queries, executor.map(scrape_magneto_query, magneto_queries)):
            add_jobs(jobs, f"Magneto365 '{q_mag}'")

    print(f"\n[*] Magneto365 por empresa objetivo ({len(target_companies)} empresas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        mag_comp_futures = [executor.submit(scrape_magneto_query, f"practicante {comp}", 1) for comp in target_companies]
        for comp, fut in zip(target_companies, mag_comp_futures):
            try:
                add_jobs(fut.result(), f"Magneto365 {comp}")
            except Exception:
                pass

    # 4. ElEmpleo.com (rutas SEO oficiales /trabajo-{slug}/medellin y /antioquia)
    elempleo_queries = list(dict.fromkeys([
        "practicante ingenieria",
        "practicante universitario",
        "practicante electronica",
        "practicante automatizacion",
        "practicante datos",
        "practicante analitica",
        "practicante power bi",
        "practicante software",
        "practicante ciberseguridad",
        "practicante fisica",
        "practicante mecatronica",
        "practicante electrica",
        "practicante mecanica",
        "practicante mantenimiento",
        "practicante procesos",
        "practicante operaciones",
        "practicante produccion",
        "practicante calidad",
        "practicante proyectos",
        "practicante biomedica",
        "practicante energia",
        "practicante instrumentacion",
        "practicante metrologia",
        "practicante materiales",
        "practicante laboratorio",
        "practicante quimica",
        "practicante riesgos",
        "practicante telecomunicaciones",
        "practicante robotica",
        "practicante innovacion",
        "practicante mineria",
        "aprendiz universitario",
    ]))
    print(f"\n[*] Rastreando ElEmpleo.com Medellín y Antioquia ({len(elempleo_queries)} búsquedas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        for q_ee, jobs in zip(elempleo_queries, executor.map(scrape_elempleo_query, elempleo_queries)):
            add_jobs(jobs, f"ElEmpleo Medellín '{q_ee}'")
        ee_ant_futs = [executor.submit(scrape_elempleo_query, q, "antioquia", 1) for q in elempleo_queries[:16]]
        for q_ee, fut in zip(elempleo_queries[:16], ee_ant_futs):
            add_jobs(fut.result(), f"ElEmpleo Antioquia '{q_ee}'")

    elempleo_nacional_queries = list(dict.fromkeys([
        "practicante ingenieria fisica",
        "practicante fisica",
        "practicante ciberseguridad",
        "practicante seguridad de la informacion",
        "practicante remoto",
        "practicante datos remoto",
        "practicante inteligencia artificial",
        "practicante cloud",
        "practicante rpa",
        "practicante actuaria",
        "practicante metrologia",
        "practicante automatizacion",
        "practicante electronica",
        "practicante biomedica",
        "practicante energia solar",
        "practicante materiales",
        "practicante mineria",
        "practicante petroleo",
    ]))
    print(f"\n[*] Rastreando ElEmpleo.com Nacional ({len(elempleo_nacional_queries)} búsquedas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        ee_nac_futs = [executor.submit(scrape_elempleo_query, q, "nacional", 1) for q in elempleo_nacional_queries]
        for q_ee, fut in zip(elempleo_nacional_queries, ee_nac_futs):
            add_jobs(fut.result(), f"ElEmpleo Nacional '{q_ee}'")

    # 5. Portales corporativos Pandapé en Antioquia (Antioquia Gold, Comfama, BIOS, TCC, Vélez, Emtelco...)
    portales_pandape = load_json(PORTALES_PANDAPE_PATH) or []
    print(f"\n[*] Rastreando {len(portales_pandape)} portales corporativos Pandapé (Antioquia)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for portal, jobs in zip(portales_pandape, executor.map(scrape_pandape_portal, portales_pandape)):
            add_jobs(jobs, f"Pandapé {portal['empresa']}")

    # 5b. Portales corporativos en Workday (filtrados para Colombia y Medellín).
    portales = load_json(PORTALES_WORKDAY_PATH) or []
    print(f"\n[*] Rastreando {len(portales)} portales corporativos Workday (Colombia/Medellín)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        for portal, jobs in zip(portales, executor.map(scrape_workday_portal, portales)):
            add_jobs(jobs, f"Workday {portal['empresa']}")

    # 5c. GetOnBoard por categorías técnicas (Datos, IA, Programación, Ciberseguridad, Hardware).
    print(f"\n[*] Rastreando GetOnBoard ({len(GETONBOARD_CATEGORIES)} categorías técnicas)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for cat, jobs in zip(GETONBOARD_CATEGORIES, executor.map(scrape_getonboard_category, GETONBOARD_CATEGORIES)):
            add_jobs(jobs, f"GetOnBoard '{cat}'")

    # 5d. Portales corporativos en Greenhouse (Colombia/Remoto).
    print(f"\n[*] Rastreando {len(GREENHOUSE_BOARDS)} portales corporativos Greenhouse...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        for (_, cname), jobs in zip(GREENHOUSE_BOARDS, executor.map(scrape_greenhouse_board, GREENHOUSE_BOARDS)):
            add_jobs(jobs, f"Greenhouse {cname}")

    # 5e. Portales corporativos en SmartRecruiters filtrados por Colombia (country=co).
    print(f"\n[*] Rastreando {len(SMARTRECRUITERS_COMPANIES)} portales corporativos SmartRecruiters (Colombia)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for (_, cname), jobs in zip(SMARTRECRUITERS_COMPANIES, executor.map(scrape_smartrecruiters_company, SMARTRECRUITERS_COMPANIES)):
            add_jobs(jobs, f"SmartRecruiters {cname}")

    # 6. LinkedIn Antioquia (unificando Medellín y todos los municipios de Antioquia con f_TPR=r2592000):
    # Primero se consultan las ramas especializadas del pénsum UNAL (Física, Radiaciones, Óptica,
    # Materiales, Energía, Instrumentación, Electrónica, Diseño Mecánico) antes de gastar cuota en paraguas.
    print(f"\n[*] Rastreando LinkedIn Antioquia para {len(SEARCH_QUERIES)} categorías del pénsum UNAL...")
    for q in SEARCH_QUERIES:
        if time_budget_exceeded(margin_seconds=600):
            print("    [!] Presupuesto de tiempo alcanzado en categorías LinkedIn; pasando a verificación.")
            break
        add_jobs(scrape_linkedin_query(q, location="Antioquia, Colombia", pages=1), f"LinkedIn '{q}'")

    umbrella_antioquia_queries = [
        "practicante",
        "practicante ingenieria",
        "estudiante en practica",
        "aprendiz universitario",
        "semillero practicantes",
        "intern engineering",
        "intern medellin",
        "data intern",
        "software intern",
        "trainee ingenieria",
    ]
    print(f"\n[*] Rastreando LinkedIn Antioquia (consultas paraguas de cobertura total)...")
    for q_umb in umbrella_antioquia_queries:
        if time_budget_exceeded(margin_seconds=540):
            break
        add_jobs(scrape_linkedin_query(q_umb, location="Antioquia, Colombia", pages=3), f"LinkedIn Antioquia paraguas '{q_umb}'")

    # 6b. LinkedIn en todo Colombia: solo sobreviven avisos remotos o híbridos.
    print(f"\n[*] Buscando prácticas remotas/híbridas en Colombia ({len(REMOTE_COLOMBIA_QUERIES)} búsquedas)...")
    for q in REMOTE_COLOMBIA_QUERIES:
        if time_budget_exceeded(margin_seconds=480):
            break
        add_jobs(scrape_linkedin_query(q, location="Colombia", pages=1), f"Colombia remoto/híbrido '{q}'")

    # 6c. Buscador web abierto: amplía el alcance a portales corporativos y bolsas
    # que no aparecen en las APIs anteriores. Las búsquedas web son pistas y la
    # página de destino se verifica antes de publicar.
    print(f"\n[*] Ampliando rastreo con {len(WEB_SEARCH_QUERIES)} búsquedas web...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        web_futures = [
            executor.submit(scrape_web_query, query, scope)
            for query, scope in WEB_SEARCH_QUERIES
        ]
        for (query, scope), future in zip(WEB_SEARCH_QUERIES, web_futures):
            try:
                jobs = future.result()
            except Exception:
                jobs = []
            add_jobs(jobs, f"Web {scope.lower()} '{query}'")

    # 7. LinkedIn por empresas prioritarias de Antioquia y sectores clave de Ingeniería Física
    # (prioriza empresas de Antioquia primero para aprovechar la cuota de LinkedIn sin saturar 429).
    antioquia_priority = [
        re.sub(r"\s*\(.*?\)", "", item["empresa"]).strip()
        for item in (load_json(EMPRESAS_ANTIOQUIA_PATH) or [])
        if isinstance(item, dict) and item.get("empresa")
    ]
    linked_companies = list(dict.fromkeys(antioquia_priority + target_companies))[:65]
    print(f"\n[*] Rastreando practicantes en {len(linked_companies)} empresas prioritarias en LinkedIn Antioquia...")
    for comp in linked_companies:
        if time_budget_exceeded(margin_seconds=300):
            print("    [!] Presupuesto de tiempo alcanzado en empresas LinkedIn; pasando a verificación.")
            break
        add_jobs(
            scrape_linkedin_query(f"practicante {comp}", location="Antioquia, Colombia", pages=1, required_company=comp),
            f"LinkedIn {comp}",
        )

    print("\n[*] Resultados crudos por fuente:")
    for fuente_nombre in ("Destacadas", "Convocatorias", "Computrabajo", "Magneto365", "ElEmpleo", "Pandapé",
                          "Workday", "GetOnBoard", "Greenhouse", "SmartRecruiters", "LinkedIn",
                          "Colombia", "Web"):
        total_fuente = crudos_por_fuente.get(fuente_nombre, 0)
        aviso = "" if total_fuente else "   <-- [!] SIN RESULTADOS: revisar si la fuente cambió o está bloqueando"
        print(f"    {fuente_nombre}: {total_fuente}{aviso}")

    print(f"\n[*] Total de vacantes únicas recolectadas: {len(collected)}")
    # Las vacantes de la corrida anterior que no reaparecieron (portal caído,
    # 429, cambio de orden) se vuelven a verificar en lugar de perderse.
    previous_jobs = load_json(OUTPUT_JSON)
    detection_history = load_detection_history()
    all_raw_jobs = merge_job_snapshots(list(collected.values()), previous_jobs if isinstance(previous_jobs, list) else [], detection_history)
    print(f"[*] Con la corrida anterior: {len(all_raw_jobs)} vacantes para verificar")
    verified_raw_jobs = filter_verified_jobs(all_raw_jobs)
    print(f"[*] Clasificando, filtrando y ordenando {len(verified_raw_jobs)} vacantes verificadas por afinidad al pénsum UNAL...")
    
    classified_jobs = []
    for j in verified_raw_jobs:
        classified = classify_and_score_job(j, config_ramas)
        if classified:
            classified_jobs.append(classified)
        
    antes_duplicados = len(classified_jobs)
    classified_jobs = deduplicate_across_sources(classified_jobs)
    print(f"[*] Duplicados entre portales fusionados: {antes_duplicados - len(classified_jobs)}")

    # Ordenar por Score de Afinidad del Pénsum
    classified_jobs.sort(key=lambda x: x.get("score_pensum", 0), reverse=True)
    sellar_registros(classified_jobs)
    
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(classified_jobs, f, ensure_ascii=False, indent=2)
    print(f" [✓] Datos JSON guardados en: {OUTPUT_JSON} ({len(classified_jobs)} vacantes afines)")
    save_detection_history(classified_jobs, detection_history)
    
    export_csv(classified_jobs)
    
    print("\n" + "="*70)
    print(" ¡RASTREO DE PRÁCTICAS COMPLETADO! Ejecuta bot_pagina.py para regenerar la página.")
    print("="*70)

if __name__ == "__main__":
    main()
