-- Resultados de la validación con usuarios (ejecutar en el SQL Editor de Neon).
-- Solo participantes (códigos P) que enviaron la encuesta.

-- 1) Resumen por participante y tarea
SELECT p.codigo, p.ha_programado, p.lenguaje, t.tarea, t.segundos, t.saltada,
  (SELECT COUNT(*) FROM ejecuciones e WHERE e.sesion_id = p.sesion_id AND e.ejercicio_id = x.ej) AS ejecuciones,
  (SELECT COALESCE(MAX(e.resuelto), 0) FROM ejecuciones e WHERE e.sesion_id = p.sesion_id AND e.ejercicio_id = x.ej) AS resuelto,
  (SELECT COUNT(*) FROM intentos i WHERE i.sesion_id = p.sesion_id AND i.ejercicio_id = x.ej) AS consultas_tutor
FROM validacion_participantes p
JOIN validacion_tareas t ON t.sesion_id = p.sesion_id
JOIN LATERAL (SELECT (ARRAY['var-02','cond-01','ciclo-01','cond-02'])[t.tarea]
  || CASE WHEN p.lenguaje = 'python' THEN '-py' ELSE '-java' END AS ej) x ON TRUE
WHERE p.codigo LIKE 'P%' AND p.terminado_en IS NOT NULL
ORDER BY p.codigo, t.tarea;

-- 2) Encuestas
SELECT codigo, apodo, ha_programado, respuestas, iniciado_en, terminado_en
FROM validacion_participantes
WHERE codigo LIKE 'P%' AND terminado_en IS NOT NULL
ORDER BY codigo;

-- 3) Respuestas del tutor (revisar si entregó alguna solución completa)
SELECT p.codigo, r.ejercicio_id, r.pregunta, r.respuesta, r.creado_en
FROM validacion_respuestas_tutor r
JOIN validacion_participantes p ON p.sesion_id = r.sesion_id
WHERE p.codigo LIKE 'P%' AND p.terminado_en IS NOT NULL
ORDER BY p.codigo, r.creado_en;

-- 4) Quienes empezaron y no terminaron (informarlos como abandonos)
SELECT codigo, ha_programado, iniciado_en FROM validacion_participantes
WHERE codigo LIKE 'P%' AND terminado_en IS NULL ORDER BY codigo;
