#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pruebas unitarias para los filtros estrictos de prácticas universitarias (bot_practicas.py)."""

from datetime import date, timedelta
import unittest

import bot_barrido_estricto as bbe
import bot_practicas as bp
import convocatorias_institucionales as ci


class TestFiltrosPracticas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config_ramas = bp.load_json(bp.CONFIG_RAMAS_PATH)
        cls.hoy = date.today()
        cls.fecha_reciente = (cls.hoy - timedelta(days=3)).isoformat()
        cls.fecha_vieja = (cls.hoy - timedelta(days=45)).isoformat()

    def _make_job(
        self,
        titulo,
        empresa,
        ubicacion="Medellín, Antioquia",
        descripcion="",
        url="https://www.computrabajo.com.co/ofertas-de-trabajo/oferta-de-trabajo-de-prueba-12345",
        fecha_publicacion=None,
        tipo_empleo="Práctica",
        estado_vigencia="Aviso abierto al momento del rastreo",
    ):
        return {
            "titulo": titulo,
            "empresa": empresa,
            "ubicacion": ubicacion,
            "descripcion_fuente": descripcion,
            "url": url,
            "fecha_publicacion": fecha_publicacion or self.fecha_reciente,
            "tipo_empleo": tipo_empleo,
            "estado_vigencia": estado_vigencia,
            "fuente": "Test",
        }

    # ------------------------------------------------------------------
    # 1. CASOS REALES QUE DEBEN PASAR (5/5)
    # ------------------------------------------------------------------
    def test_deben_pasar_casos_reales(self):
        casos_validos = [
            self._make_job(
                titulo="Intern Developer (R26-8114)",
                empresa="Rockwell Automation",
                ubicacion="Medellín, Antioquia",
                descripcion=(
                    "We are looking for an undergraduate engineering student (Software, Physics, "
                    "Electronics or Automation) to work with Python, PLC integration and industrial data."
                ),
                url="https://rockwellautomation.wd1.myworkdayjobs.com/External_Rockwell_Automation/job/Medellin/Intern-Developer_R26-8114",
            ),
            self._make_job(
                titulo="Practicante Transformación Digital y Mejora Continua",
                empresa="Kimberly-Clark",
                ubicacion="Medellín, Antioquia",
                descripcion=(
                    "Buscamos estudiante universitario de últimos semestres de Ingeniería Industrial, "
                    "Física, Electrónica o Sistemas para liderar proyectos de automatización, Power BI y mejora continua."
                ),
            ),
            self._make_job(
                titulo="Practicante Análisis de Datos",
                empresa="Mercado Libre",
                ubicacion="Colombia · Remoto",
                descripcion=(
                    "Estudiante universitario de Ingeniería, Física, Estadística o Ciencia de Datos "
                    "con conocimientos en SQL, Python y BI para analítica de operaciones."
                ),
            ),
            self._make_job(
                titulo="Practicante Universitario de Mantenimiento",
                empresa="Cabot",
                ubicacion="Cartagena, Bolívar",
                descripcion=(
                    "Estudiante universitario de Ingeniería Mecánica, Electromecánica, Eléctrica o Física "
                    "para apoyar confiabilidad y mantenimiento industrial de planta."
                ),
            ),
            self._make_job(
                titulo="Practicante Profesional Ingeniería Industrial",
                empresa="Leonisa",
                ubicacion="Medellín, Antioquia",
                descripcion=(
                    "Estudiante universitario de pregrado en Ingeniería Industrial o afines para apoyar "
                    "mejora continua, control de procesos productivos y análisis de indicadores en planta."
                ),
            ),
        ]

        for job in casos_validos:
            with self.subTest(caso=f"{job['empresa']} - {job['titulo']}"):
                self.assertFalse(
                    bp.title_is_out_of_profile(
                        job["titulo"], job["descripcion_fuente"], company=job["empresa"]
                    ),
                    msg=f"No debería descartarse en title_is_out_of_profile: {job['titulo']}",
                )
                self.assertTrue(
                    bp.is_in_target_location(dict(job)),
                    msg=f"Debería aprobar ubicación objetivo: {job['empresa']} ({job['ubicacion']})",
                )
                classified = bp.classify_and_score_job(dict(job), self.config_ramas)
                self.assertIsNotNone(
                    classified,
                    msg=f"Debería aprobar classify_and_score_job: {job['empresa']} - {job['titulo']}",
                )

    # ------------------------------------------------------------------
    # 2. CASOS REALES QUE DEBEN RECHAZARSE (11/11)
    # ------------------------------------------------------------------
    def test_deben_rechazarse_casos_reales(self):
        casos_rechazados = [
            self._make_job(
                titulo="Auxiliar Administrativo",
                empresa="IGGA",
                descripcion="Apoyo administrativo, archivo y documentación general.",
            ),
            self._make_job(
                titulo="Practicante Almacén y Logística",
                empresa="Interaseo",
                descripcion="Control de bodega, despachos e inventarios.",
            ),
            self._make_job(
                titulo="Aprendiz Procesamiento de Facturas",
                empresa="Holcim",
                descripcion="Verificación y radicación de facturas y pagos a proveedores.",
            ),
            self._make_job(
                titulo="Tecnólogo Electricidad Aprendiz SENA",
                empresa="Technip",
                descripcion="Aprendiz SENA en etapa productiva de tecnología en electricidad industrial.",
            ),
            self._make_job(
                titulo="Structural Student (sena)",
                empresa="Hatch",
                descripcion="Student (SENA) supporting structural drafting for engineering projects.",
            ),
            self._make_job(
                titulo="Practicante Soporte Técnico",
                empresa="D1",
                descripcion="Mesa de ayuda, mantenimiento de computadores e impresoras.",
            ),
            self._make_job(
                titulo="Aprendiz Etapa Lectiva",
                empresa="Envía",
                descripcion="Patrocinio SENA en etapa lectiva y productiva.",
            ),
            self._make_job(
                titulo="Practicante Administrativo en Salud",
                empresa="Omnisalud",
                descripcion="Apoyo administrativo en IPS, autorizaciones y radicación.",
            ),
            self._make_job(
                titulo="Practicante Ventas",
                empresa="BIOS",
                descripcion="Apoyo al equipo comercial y seguimiento de ventas regionales.",
            ),
            self._make_job(
                titulo="Practicante Administrativo",
                empresa="Aris Mining",
                descripcion="Apoyo administrativo en oficina de operaciones mineras.",
            ),
            self._make_job(
                titulo="Practicante Almacén de Activos de TI",
                empresa="Stanley Black & Decker",
                descripcion="Control de inventario de activos de TI y bodega.",
            ),
            # Variante disfrazada real de Stanley Black & Decker: título "Practicante de IT"
            self._make_job(
                titulo="Practicante de IT",
                empresa="Stanley Black & Decker",
                descripcion=(
                    "Asistente Administrativo – Almacén de Activos de TI. "
                    "Entrega de equipos, control de inventarios y archivo de actas."
                ),
            ),
        ]

        for job in casos_rechazados:
            with self.subTest(caso=f"{job['empresa']} - {job['titulo']}"):
                self.assertTrue(
                    bp.title_is_out_of_profile(
                        job["titulo"], job["descripcion_fuente"], company=job["empresa"]
                    ),
                    msg=f"Debería rechazarse en title_is_out_of_profile: {job['empresa']} - {job['titulo']}",
                )
                classified = bp.classify_and_score_job(dict(job), self.config_ramas)
                self.assertIsNone(
                    classified,
                    msg=f"Debería rechazarse en classify_and_score_job: {job['empresa']} - {job['titulo']}",
                )

    # ------------------------------------------------------------------
    # 3. REGLAS SENA / RESCATE UNIVERSITARIO / LISTA NEGRA EXTENDIDA
    # ------------------------------------------------------------------
    def test_sena_y_rescate_universitario(self):
        # Media (10° - 13°) y solo tecnólogo deben rechazarse
        self.assertTrue(
            bp.is_sena_or_tech_only(
                "Aprendiz de Mantenimiento",
                "Educación mínima: Educación Media (10° - 13°). Buscamos técnico o tecnólogo.",
            )
        )
        self.assertTrue(
            bp.is_sena_or_tech_only(
                "Practicante Desarrollo",
                "Requisito: solo tecnólogo en análisis y desarrollo de software.",
            )
        )
        # Contrato de aprendizaje SENA que explícitamente pide universitario en ingeniería/datos SÍ pasa
        self.assertFalse(
            bp.is_sena_or_tech_only(
                "Practicante Universitario de Ingeniería de Datos",
                "Vinculación por contrato de aprendizaje SENA para estudiante universitario de Ingeniería o Ciencia de Datos.",
            )
        )

    def test_lista_negra_terminos_normalizados(self):
        titulos_bloqueados = [
            "Practicante de Nómina y Talento Humano",
            "Practicante Contabilidad y Cartera",
            "Practicante Gestión Humana",
            "Practicante Servicio al Cliente y Call Center",
            "Practicante de Compras y Abastecimiento",
            "Practicante Soporte TI Helpdesk",
            "Practicante Alimentos y Bebidas",
            "Practicante Ensamble Electrónico",
            "Practicante Mercadeo y Comercial",
            "Practicante de Recepción y Pagos",
        ]
        for titulo in titulos_bloqueados:
            with self.subTest(titulo=titulo):
                self.assertTrue(bp.title_is_out_of_profile(titulo, ""))

    def test_lista_blanca_positiva_obligatoria(self):
        # Sin nivel universitario (aprendiz sin mención de pregrado/universitario/ingeniería) debe rechazarse
        job_sin_univ = self._make_job(
            titulo="Aprendiz de Mantenimiento",
            empresa="Empresa Industrial",
            descripcion="Apoyo en taller de mantenimiento de máquinas de planta.",
        )
        self.assertIsNone(bp.classify_and_score_job(job_sin_univ, self.config_ramas))

        # Universitario sin ninguna señal técnica fuerte debe rechazarse
        job_sin_tech = self._make_job(
            titulo="Practicante Universitario",
            empresa="Empresa Genérica",
            descripcion="Estudiante universitario para apoyo general en oficina y trámites.",
        )
        self.assertIsNone(bp.classify_and_score_job(job_sin_tech, self.config_ramas))

    # ------------------------------------------------------------------
    # 4. METADATOS, FRESCURA (30 DÍAS), CIERRE, CIUDAD Y SENIORIDAD
    # ------------------------------------------------------------------
    def test_frescura_30_dias_y_vacantes_cerradas(self):
        self.assertEqual(bp.MAX_DIAS_PUBLICACION, 30)
        self.assertEqual(ci.DIAS_MAXIMOS_SIN_CIERRE, 30)

        # > 30 días en ISO -> rechazada
        job_viejo = self._make_job(
            titulo="Practicante Universitario Ciencia de Datos",
            empresa="Tech Corp",
            descripcion="Estudiante universitario de Ingeniería o Física para Python y SQL.",
            fecha_publicacion=self.fecha_vieja,
        )
        self.assertIsNone(bp.classify_and_score_job(job_viejo, self.config_ramas))

        # Texto relativo > 30 días -> stale
        self.assertTrue(bp.is_publication_stale("Hace 35 días", today=self.hoy))
        self.assertTrue(bp.is_publication_stale("Hace 2 meses", today=self.hoy))
        self.assertTrue(bp.is_publication_stale("10 de octubre", today=date(2026, 12, 6)))
        self.assertFalse(bp.is_publication_stale("Hace 12 días", today=self.hoy))

        # Vacante cerrada ("No se aceptan solicitudes") -> rechazada
        job_cerrado = self._make_job(
            titulo="Practicante Universitario Ciencia de Datos",
            empresa="Tech Corp",
            descripcion="No se aceptan solicitudes. Estudiante universitario de Ingeniería para Python y SQL.",
        )
        self.assertIsNone(bp.classify_and_score_job(job_cerrado, self.config_ramas))

    def test_coherencia_ciudad_url_y_descripcion(self):
        # URL de ElEmpleo con "bogota" pero marcada erróneamente como Medellín
        job_elempleo = self._make_job(
            titulo="Practicante Universitario Desarrollo de Software",
            empresa="Tech CO",
            ubicacion="Medellín, Antioquia",
            descripcion="Estudiante universitario de Ingeniería de Sistemas o Física con Python y SQL.",
            url="https://www.elempleo.com/co/ofertas-trabajo/practicante-desarrollo-bogota-1886793989",
        )
        bp.validate_and_fix_city_coherence(job_elempleo)
        self.assertEqual(job_elempleo["ubicacion"], "Bogotá, D.C.")
        self.assertTrue(job_elempleo.get("ubicacion_corregida"))
        self.assertEqual(job_elempleo.get("search_scope"), "COLOMBIA")

        # Descripción declara Ubicación: Cali pero reportada como Medellín
        job_desc_cali = self._make_job(
            titulo="Practicante Universitario Automatización",
            empresa="Planta Industrial",
            ubicacion="Medellín, Antioquia",
            descripcion="Ubicación: Cali, Valle del Cauca. Estudiante universitario de Ingeniería Electrónica.",
            url="https://www.computrabajo.com.co/ofertas-de-trabajo/oferta-de-trabajo-123",
        )
        bp.validate_and_fix_city_coherence(job_desc_cali)
        self.assertEqual(job_desc_cali["ubicacion"], "Cali, Valle del Cauca")

    def test_excluir_senior_y_experiencia(self):
        casos_exp = [
            ("Senior Data Engineer", "Python, SQL, Spark"),
            ("Principal Automation Engineer", "PLC y SCADA"),
            ("Lead Software Developer", "Python y AWS"),
            ("Practicante Ingeniería de Datos", "Requisito obligatorio: +2 años de experiencia en SQL y Power BI."),
            ("Ingeniero de Automatización", "Mínimo +5 años de experiencia en control industrial."),
        ]
        for titulo, desc in casos_exp:
            with self.subTest(titulo=titulo):
                self.assertTrue(bp.is_senior_or_experienced_role(titulo, desc))
                self.assertTrue(bp.title_is_out_of_profile(titulo, desc))

        # Historia de la empresa ("más de 50 años en el mercado") NO debe disparar el filtro
        self.assertFalse(
            bp.is_senior_or_experienced_role(
                "Practicante Universitario de Mantenimiento",
                "Somos una compañía con más de 50 años en el mercado y 30 años de trayectoria industrial.",
            )
        )

    # ------------------------------------------------------------------
    # 5. ALERTAS DE INGLÉS B2+/C1 Y CERTIFICACIONES PAGAS + PRIORIDAD GEO
    # ------------------------------------------------------------------
    def test_alertas_ingles_y_certificaciones_pagas(self):
        job_con_alertas = self._make_job(
            titulo="Cloud & FinOps Intern",
            empresa="Multinacional Tech",
            ubicacion="Colombia · Remoto",
            descripcion=(
                "Undergraduate Engineering student with Python and SQL. "
                "Mandatory English C1 conversational and AZ-900 + FinOps certification required."
            ),
        )
        classified = bp.classify_and_score_job(job_con_alertas, self.config_ramas)
        self.assertIsNotNone(classified)
        self.assertTrue(classified["alerta_ingles_alto"])
        self.assertTrue(classified["alerta_certificacion_paga"])
        self.assertTrue(any("B2+/C1" in a for a in classified["alertas_requisitos"]))
        self.assertTrue(any("AZ-900" in a and "FINOPS" in a for a in classified["alertas_requisitos"]))

        # Nivel B1 lectura técnica NO debe activar alerta
        alertas_b1 = bp.detect_requirement_alerts(
            "Practicante Universitario de Datos",
            "Nivel de inglés B1 (lectura técnica de documentación). Python y Power BI.",
        )
        self.assertFalse(alertas_b1["alerta_ingles_alto"])
        self.assertFalse(alertas_b1["alerta_certificacion_paga"])

    def test_priorizacion_geografica(self):
        desc = "Estudiante universitario de Ingeniería Física o Electrónica con Python y SQL."
        job_med = bp.classify_and_score_job(
            self._make_job("Practicante Universitario de Datos", "Empresa A", "Medellín, Antioquia", desc),
            self.config_ramas,
        )
        job_rem = bp.classify_and_score_job(
            self._make_job("Practicante Universitario de Datos", "Empresa A", "Bogotá · Remoto", desc),
            self.config_ramas,
        )
        job_ctg = bp.classify_and_score_job(
            self._make_job("Practicante Universitario de Datos", "Empresa A", "Cartagena, Bolívar", desc),
            self.config_ramas,
        )
        self.assertGreater(job_med["score_pensum"], job_rem["score_pensum"])
        self.assertGreater(job_rem["score_pensum"], job_ctg["score_pensum"])

        # Fuera de Colombia debe rechazarse en is_in_target_location
        job_mx = self._make_job("Intern Developer", "Global Tech", "Ciudad de México, México", desc)
        self.assertFalse(bp.is_in_target_location(job_mx))

        # Presencial fuera de Antioquia: aceptar núcleo técnico (Mantenimiento/Metrología) y rechazar Industrial genérico en Bogotá
        job_bog_ind = self._make_job(
            "Practicante Ingeniería Industrial",
            "Alkosto",
            "Bogotá, D.C.",
            "Estudiante universitario de Ingeniería Industrial para apoyo en tienda Bogotá.",
        )
        self.assertFalse(bp.is_in_target_location(job_bog_ind))
        job_cali_met = self._make_job(
            "Practicante Metrología Ingeniería Cali",
            "SYNLAB Colombia",
            "Cali, Valle del Cauca",
            "Estudiante universitario de Ingeniería Física, Electrónica o Biomédica para metrología.",
        )
        self.assertTrue(bp.is_in_target_location(job_cali_met))

    def test_regresiones_falsos_positivos_github_actions(self):
        """Casos reales filtrados tras revisar la corrida automática de GitHub Actions."""
        falsos_positivos = [
            self._make_job(
                titulo="Civil Engineer Intern",
                empresa="Arup",
                ubicacion="Bogotá, D.C.",
                descripcion="Undergraduate civil engineering student for built environment projects.",
            ),
            self._make_job(
                titulo="Practicante - Arquitectura e Ingenieria Civil",
                empresa="Genfar",
                ubicacion="Cali, Valle del Cauca",
                descripcion="Práctica Universitaria Ingeniería Civil & Arquitectura Full time.",
            ),
            self._make_job(
                titulo="Aprendiz en Sistema, Desarrollo de Software o Afines",
                empresa="emtelco",
                ubicacion="Medellín, Antioquia",
                descripcion="¿Estudias una técnica o tecnología en Sistemas? Tu futuro profesional es nuestra prioridad.",
            ),
            self._make_job(
                titulo="Aprendiz de Analítica de datos",
                empresa="Jiro S.A.",
                ubicacion="Medellín, Antioquia",
                descripcion="Buscamos estudiante de tecnica o tecnologia en gestion de analitica para crecer profesionalmente.",
            ),
            self._make_job(
                titulo="Aprendiz Calidad",
                empresa="Medical Supplies",
                ubicacion="La Estrella, Antioquia",
                descripcion="Preferiblemente tecnólogo(a) en Calidad en área de Producción.",
            ),
            self._make_job(
                titulo="Practicante Universitario - Control Interno",
                empresa="Arturo Calle",
                ubicacion="Bogotá, D.C.",
                descripcion="Ingeniería Industrial o Administración para el control y la gestión comercial.",
            ),
            self._make_job(
                titulo="Practicante Profesional Control de Activos",
                empresa="IFCO SYSTEMS",
                ubicacion="Bogotá, D.C.",
                descripcion="Practicante Profesional (Control de Activos y Cobros), gestión documental y cartera.",
            ),
            self._make_job(
                titulo="Practicante universitario(a) de protección de datos - bogotá",
                empresa="GRUPO MOK COLOMBIA SAS",
                ubicacion="Bogotá, D.C.",
                descripcion="Gestión jurídica, documental y Protección de Datos Personales (habeas data).",
            ),
            self._make_job(
                titulo="Go-to-Market & Business Operations Intern",
                empresa="Motorola Mobility",
                ubicacion="Bogotá, D.C.",
                descripcion="Supporting Go-to-Market operations and commercial reporting.",
            ),
            self._make_job(
                titulo="Practicante Universitario de Gestión de Proyectos y Operaciones",
                empresa="vivo Colombia",
                ubicacion="Bogotá, D.C.",
                descripcion="Apoyar los procesos de Inventarios y Shop Display y gestión administrativa de las áreas.",
            ),
            self._make_job(
                titulo="Practicante en Soporte y Telecomunicaciones",
                empresa="Empresa Confidencial",
                ubicacion="Medellín, Antioquia",
                descripcion="Estudiantes de telecomunicaciones.",
                url="https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-practicante-en-soporte-y-telecomunicaciones-tecnico-o-tecnologo-en-medellin-1234",
            ),
            self._make_job(
                titulo="Practicante Universitario Ingeniería Civil",
                empresa="Empresa Confidencial",
                ubicacion="Bogotá, D.C.",
                descripcion="Multinacional retail busca aprendices técnicos para crecimiento profesional.",
                url="https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-practicante-universitario-ingenieria-civil-administracion-de-empresas-o-programas-administrativos-en-bogota-dc-1234",
            ),
            self._make_job(
                titulo="Practicante",
                empresa="MetLife Colombia",
                ubicacion="Bogotá, D.C.",
                descripcion="Liderando la transformación global de la industria de seguros con más de 150 años de trayectoria.",
            ),
            self._make_job(
                titulo="Practicante De Ingeniería De Sistemas Aco Nutresa",
                empresa="ACO",
                ubicacion="Bogotá, D.C. · híbrido",
                descripcion="Estudiante universitario de Ingeniería de Sistemas. Brindar apoyo al equipo de Mesa de Ayuda y soporte técnico de primer nivel.",
            ),
            self._make_job(
                titulo="Practicante de Producción",
                empresa="Landers y CIA",
                ubicacion="Medellín, Antioquia",
                descripcion="Buscamos Practicante de Producción - Tecnólogo para apoyar los procesos administrativos del área de producción.",
                url="https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-practicante-de-produccion-tecnologo-en-medellin-1234",
            ),
            self._make_job(
                titulo="Practicante Planeación de la producción",
                empresa="Turia GBS",
                ubicacion="Medellín, Antioquia",
                descripcion="Estudiantes de Ingeniería Industrial para realizar prácticas profesionales en nuestro equipo de Ventas.",
            ),
        ]
        for job in falsos_positivos:
            with self.subTest(caso=f"{job['empresa']} - {job['titulo']}"):
                self.assertIsNone(
                    bp.classify_and_score_job(dict(job), self.config_ramas),
                    msg=f"Falso positivo NO debería pasar: {job['empresa']} - {job['titulo']}",
                )

    def test_bot_barrido_estricto_dedup_geo_y_reporte(self):
        """Valida extracción de IDs, deduplicación, cobertura extendida y reporte Markdown del bot extra."""
        import os
        import tempfile

        self.assertEqual(
            bbe.job_id_token("https://co.linkedin.com/jobs/view/intern-developer-at-rockwell-4492236345"),
            "li:4492236345",
        )
        self.assertEqual(
            bbe.job_id_token("https://www.magneto365.com/co/empleos/practicante-analitica-1173328"),
            "mg:1173328",
        )
        self.assertEqual(
            bbe.job_id_token("https://rockwellautomation.wd1.myworkdayjobs.com/External/job/Medellin/Intern_R26-8114"),
            "wd:R26-8114",
        )

        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tmp:
            tmp.write(
                "| 1 | Rockwell | [Postular](https://co.linkedin.com/jobs/view/4492236345) |\n"
                "| 2 | Comfama | [Postular](https://www.magneto365.com/co/empleos/analitica-1173328) |\n"
            )
            tmp_path = tmp.name
        try:
            urls, ids = bbe.extract_existing_fingerprints([tmp_path])
            # Debe detectar el mismo ID de LinkedIn incluso con slug distinto
            self.assertTrue(
                bbe.is_already_seen(
                    "https://co.linkedin.com/jobs/view/intern-developer-at-rockwell-automation-4492236345",
                    urls,
                    ids,
                )
            )
            self.assertFalse(
                bbe.is_already_seen(
                    "https://co.linkedin.com/jobs/view/otra-oferta-4499999999",
                    urls,
                    ids,
                )
            )
        finally:
            os.unlink(tmp_path)

        # Nacional técnico fuerte (ej. UPL Manufactura Madrid, Cundinamarca) entra en barrido extendido,
        # pero queda fuera cuando se activa --solo-antioquia.
        job_upl = self._make_job(
            titulo="Practicante Universitario de Procesos e Ingeniería (Manufactura) 2027-1",
            empresa="UPL",
            ubicacion="Madrid, Cundinamarca",
            descripcion="Estudiante universitario de Ingeniería para automatización, confiabilidad y mantenimiento.",
        )
        self.assertTrue(bbe.is_in_extended_colombia_geo(dict(job_upl), solo_antioquia=False))
        self.assertFalse(bbe.is_in_extended_colombia_geo(dict(job_upl), solo_antioquia=True))
        self.assertEqual(bbe.classify_geo_tier(job_upl), "3_NACIONAL_TECNICO")

        classified = bp.classify_and_score_job(dict(job_upl), self.config_ramas)
        classified["tier_geo"] = bbe.classify_geo_tier(classified)
        md = bbe.render_markdown_report([classified], fecha_iso="2026-12-10")
        self.assertIn("Prioridad 3 — Nacional Técnico Universitario Fuerte", md)
        self.assertIn("UPL", md)
        self.assertIn("Madrid, Cundinamarca", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
