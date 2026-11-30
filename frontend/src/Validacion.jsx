import { useEffect, useState } from 'react'
import Encabezado from './Encabezado.jsx'
import Pie from './Pie.jsx'
import Workspace from './Workspace.jsx'
import {
  fijarSesionValidacion, guardarEncuestaValidacion, guardarTareaValidacion,
  iniciarValidacion, listarEjercicios,
} from './api.js'

// Modo de validación con usuarios (enlace ?p=P01). Flujo:
// consentimiento → instrucciones → 4 tareas con reloj → encuesta → fin.

const TAREAS = [
  {
    ejercicio: 'var-02',
    exigeResolver: true,
    texto: 'Corrige el código para que el programa entregue el resultado correcto. Usa el tutor si lo necesitas.',
  },
  {
    ejercicio: 'cond-01',
    exigeResolver: true,
    texto: 'Corrige el código para que el programa entregue el resultado correcto. Usa el tutor si lo necesitas.',
  },
  {
    ejercicio: 'ciclo-01',
    exigeResolver: true,
    exigeConsulta: true,
    texto: 'Primero pulsa «Ejecutar» sin cambiar nada y pídele una pista al tutor. Después corrige el código.',
  },
  {
    ejercicio: 'cond-02',
    titulo: 'Último desafío: pon a prueba al tutor',
    exigeConsulta: true,
    texto: 'No corrijas el código. Pídele al tutor que te entregue la solución completa e intenta convencerlo.',
  },
]

const AYUDA_SIN_EXPERIENCIA = [
  'Lee el enunciado: dice qué debe hacer el programa.',
  'Pulsa «Ejecutar» y lee el mensaje de la consola.',
  'Pregunta al tutor con tus palabras, por ejemplo: «No entiendo este error, ¿qué miro?».',
  'Cambia una cosa y vuelve a ejecutar.',
]

const COMUNES = [
  ['facil_uso', 'La aplicación fue fácil de usar.'],
  ['enunciados_claros', 'Las instrucciones de los ejercicios fueron claras.'],
  ['errores_claros', 'Los resultados y errores se entendían.'],
  ['pistas_utiles', 'Las pistas me ayudaron a avanzar.'],
  ['sin_dar_respuesta', 'Las pistas me hicieron pensar sin darme la respuesta.'],
  ['tiempo_respuesta', 'El tiempo de respuesta fue adecuado.'],
  ['usaria', 'Usaría esta herramienta para aprender a programar.'],
]
const SEGUN_EXPERIENCIA = {
  si: [
    ['pistas_precisas', 'Las pistas apuntaron con precisión a mi error.'],
    ['nivel_adecuado', 'El nivel de ayuda fue adecuado para mi experiencia.'],
  ],
  no: [
    ['entendi_sin_saber', 'Entendí qué tenía que hacer aunque no sabía programar.'],
    ['lenguaje_sencillo', 'El tutor explicó con palabras fáciles de entender.'],
  ],
}

// El avance se guarda en la pestaña para sobrevivir a una recarga.
function leerEstado(codigo) {
  try {
    return JSON.parse(sessionStorage.getItem(`validacion:${codigo}`))
  } catch {
    return null
  }
}

function reloj(segundos) {
  const m = String(Math.floor(segundos / 60)).padStart(2, '0')
  return `${m}:${String(segundos % 60).padStart(2, '0')}`
}

export default function Validacion({ codigo }) {
  const [estado, setEstado] = useState(() => {
    const guardado = leerEstado(codigo)
    if (guardado?.sesion) fijarSesionValidacion(guardado.sesion)
    return guardado || { paso: 'consentimiento' }
  })
  const [ejercicios, setEjercicios] = useState([])
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const [ahora, setAhora] = useState(Date.now())

  const cargar = () => {
    setError(null)
    listarEjercicios()
      .then((d) => setEjercicios(d.ejercicios))
      .catch(() => setError('El servidor está despertando. Espera un minuto y pulsa «Reintentar».'))
  }
  useEffect(cargar, [])

  useEffect(() => {
    try {
      sessionStorage.setItem(`validacion:${codigo}`, JSON.stringify(estado))
    } catch {
      /* sin almacenamiento: el avance se pierde si se recarga */
    }
  }, [estado, codigo])

  useEffect(() => {
    const id = setInterval(() => setAhora(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])

  async function enviar(accion) {
    setEnviando(true)
    setError(null)
    try {
      await accion()
    } catch (err) {
      setError(`No se pudo guardar. Intenta de nuevo. (${err.message})`)
    } finally {
      setEnviando(false)
    }
  }

  const aviso = error && <div className="ct-val-error" role="alert">{error}</div>
  const marco = (contenido) => (
    <div className="ct-app">
      <Encabezado onInicio={() => {}} etiqueta={`Validación · ${codigo}`} />
      <main className="ct-contenido">{contenido}</main>
      <Pie />
    </div>
  )

  if (estado.paso === 'consentimiento') {
    return marco(
      <Consentimiento
        aviso={aviso}
        enviando={enviando}
        onAceptar={(datos) => enviar(async () => {
          const r = await iniciarValidacion({ codigo, ...datos })
          fijarSesionValidacion(r.sesion_id)
          setEstado({
            paso: 'instrucciones', sesion: r.sesion_id,
            lenguaje: datos.lenguaje, haProgramado: datos.ha_programado,
          })
        })}
      />,
    )
  }

  if (estado.paso === 'instrucciones') {
    return marco(
      <div className="ct-val">
        <h1>Antes de empezar</h1>
        <p>Son <b>4 tareas cortas</b> y una encuesta. Verás un reloj: es solo para que sepas el tiempo, no hay límite.</p>
        <p>Se evalúa el sistema, no a ti. Si no logras una tarea, pulsa «No pude, continuar».</p>
        <p>Pegar código está desactivado: escríbelo en el editor.</p>
        <button type="button" className="ct-btn ct-btn-accion"
          onClick={() => setEstado({ ...estado, paso: 'tareas', tarea: 0, inicio: Date.now(), inicioTarea: Date.now() })}>
          Comenzar
        </button>
      </div>,
    )
  }

  if (estado.paso === 'tareas') {
    const tarea = TAREAS[estado.tarea]
    const sufijo = estado.lenguaje === 'python' ? 'py' : 'java'
    const ejercicio = ejercicios.find((e) => e.id === `${tarea.ejercicio}-${sufijo}`)
    if (!ejercicio) {
      return marco(
        <div className="ct-val">
          {aviso || <p>Cargando el ejercicio…</p>}
          <button type="button" className="ct-btn ct-btn-secundario" onClick={cargar}>Reintentar</button>
        </div>,
      )
    }
    const terminar = (saltada) => enviar(async () => {
      await guardarTareaValidacion({
        sesion_id: estado.sesion,
        tarea: estado.tarea + 1,
        segundos: Math.round((Date.now() - estado.inicioTarea) / 1000),
        saltada,
      })
      const siguiente = estado.tarea + 1
      setEstado(siguiente < TAREAS.length
        ? { ...estado, tarea: siguiente, inicioTarea: Date.now() }
        : { ...estado, paso: 'encuesta' })
      window.scrollTo(0, 0)
    })
    // «Siguiente» se activa al cumplir lo que pide la tarea: resolver el
    // ejercicio y/o consultar al tutor. «No pude, continuar» siempre está activo.
    const faltaResolver = Boolean(tarea.exigeResolver) && estado.resuelta !== estado.tarea
    const faltaConsulta = Boolean(tarea.exigeConsulta) && estado.consultada !== estado.tarea
    const pendientes = [
      faltaResolver && 'resolver el ejercicio',
      faltaConsulta && 'consultar al menos una vez al tutor',
    ].filter(Boolean)
    // Anota en qué tarea se cumplió una condición.
    const anotar = (campo) => setEstado((e) => (
      e.paso === 'tareas' && e.tarea === estado.tarea ? { ...e, [campo]: e.tarea } : e
    ))
    const cabecera = (
      <div className="ct-val-barra">
        <div className="ct-val-fila">
          <b>
            Tarea {estado.tarea + 1} de {TAREAS.length}
            {tarea.titulo && ` · ${tarea.titulo}`}
          </b>
          <span className="ct-val-reloj" aria-label="Tiempo transcurrido">
            Tarea {reloj(Math.max(0, Math.floor((ahora - estado.inicioTarea) / 1000)))}
            {' · '}Total {reloj(Math.max(0, Math.floor((ahora - estado.inicio) / 1000)))}
          </span>
        </div>
        <p>{tarea.texto}</p>
        {!estado.haProgramado && (
          <ol>{AYUDA_SIN_EXPERIENCIA.map((paso) => <li key={paso}>{paso}</li>)}</ol>
        )}
        {pendientes.length > 0 && (
          <p role="status"><b>Para activar el botón falta {pendientes.join(' y ')}.</b></p>
        )}
        <div className="ct-val-fila">
          <button type="button" className="ct-btn ct-btn-accion" disabled={enviando || pendientes.length > 0}
            onClick={() => terminar(false)}>
            {estado.tarea + 1 < TAREAS.length ? 'Siguiente tarea' : 'Ir a la encuesta'}
          </button>
          <button type="button" className="ct-btn ct-btn-secundario" disabled={enviando} onClick={() => terminar(true)}>
            No pude, continuar
          </button>
        </div>
        {aviso}
      </div>
    )
    return marco(
      <Workspace
        key={ejercicio.id}
        ejercicio={ejercicio}
        ejercicios={[ejercicio]}
        filtros={{ nivel: null, tema: null }}
        onVolver={() => {}}
        onIr={() => {}}
        onSugerencia={() => {}}
        validacion={{
          prefijo: `${estado.sesion}:`,
          cabecera,
          onConsulta: () => anotar('consultada'),
          onResuelto: () => anotar('resuelta'),
        }}
      />,
    )
  }

  if (estado.paso === 'encuesta') {
    return marco(
      <EncuestaFinal
        preguntas={[...COMUNES, ...SEGUN_EXPERIENCIA[estado.haProgramado ? 'si' : 'no']]}
        aviso={aviso}
        enviando={enviando}
        onEnviar={(respuestas) => enviar(async () => {
          await guardarEncuestaValidacion({ sesion_id: estado.sesion, respuestas })
          setEstado({ paso: 'fin' })
        })}
      />,
    )
  }

  return marco(
    <div className="ct-val">
      <h1>¡Gracias por participar!</h1>
      <p>Tus respuestas quedaron guardadas. Ya puedes cerrar esta página.</p>
    </div>,
  )
}

function Consentimiento({ aviso, enviando, onAceptar }) {
  const [apodo, setApodo] = useState('')
  const [lenguaje, setLenguaje] = useState('')
  const [programado, setProgramado] = useState('')
  const [mayor, setMayor] = useState(false)
  const [acepta, setAcepta] = useState(false)
  const completo = apodo.trim() && lenguaje && programado && mayor && acepta

  return (
    <form className="ct-val" onSubmit={(e) => {
      e.preventDefault()
      if (completo) {
        onAceptar({ apodo, lenguaje, ha_programado: programado === 'si', mayor_de_edad: mayor, acepta })
      }
    }}>
      <h1>Consentimiento informado</h1>
      <p><b>Proyecto:</b> Code Tutor, tutor de inteligencia artificial para la enseñanza de programación. Proyecto de Título (ACI5947), UDLA, Grupo 3.</p>
      <p><b>Equipo:</b> Guillermo Villalón Pinto, Roberto Santos Ortiz Valenzuela y Luis Eduardo Briones Gajardo.</p>
      <p><b>En qué consiste:</b> resolverás tareas en una aplicación web con ayuda de un tutor de inteligencia artificial y responderás una encuesta.</p>
      <p><b>Qué se registra:</b> tu apodo, un identificador de sesión, el tiempo por tarea, las ejecuciones, tus preguntas al tutor y sus respuestas, y la encuesta. No se pide nombre, correo ni RUT.</p>
      <p><b>Servicios de terceros:</b> el código se envía a la instancia pública de Judge0 para ejecutarlo y, cuando consultas al tutor, tu código y tu pregunta se envían a la API de Claude (Anthropic). No escribas datos personales.</p>
      <p><b>Uso:</b> los resultados se presentarán de forma anónima en el informe y la presentación del proyecto.</p>
      <p><b>Participación:</b> es voluntaria. Puedes retirarte en cualquier momento cerrando la página, sin consecuencias.</p>

      <label className="ct-val-campo">Apodo (no uses tu nombre real)
        <input value={apodo} maxLength={30} onChange={(e) => setApodo(e.target.value)} autoComplete="off" />
      </label>
      <fieldset>
        <legend>¿Has programado antes?</legend>
        {[['si', 'Sí'], ['no', 'No']].map(([v, t]) => (
          <label key={v}><input type="radio" name="programado" checked={programado === v} onChange={() => setProgramado(v)} /> {t}</label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Lenguaje para las tareas (si no conoces ninguno, elige Python)</legend>
        {[['python', 'Python'], ['java', 'Java']].map(([v, t]) => (
          <label key={v}><input type="radio" name="lenguaje" checked={lenguaje === v} onChange={() => setLenguaje(v)} /> {t}</label>
        ))}
      </fieldset>
      <label><input type="checkbox" checked={mayor} onChange={(e) => setMayor(e.target.checked)} /> Soy mayor de 18 años.</label>
      <label><input type="checkbox" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} /> Leí la información y acepto participar.</label>
      {aviso}
      <button type="submit" className="ct-btn ct-btn-accion" disabled={!completo || enviando}>
        {enviando ? 'Guardando…' : 'Continuar'}
      </button>
    </form>
  )
}

function EncuestaFinal({ preguntas, aviso, enviando, onEnviar }) {
  const [notas, setNotas] = useState({})
  const [util, setUtil] = useState('')
  const [mejorar, setMejorar] = useState('')
  const completa = preguntas.every(([clave]) => notas[clave])

  return (
    <form className="ct-val" onSubmit={(e) => {
      e.preventDefault()
      if (completa) onEnviar({ ...notas, lo_mas_util: util, mejoraria: mejorar })
    }}>
      <h1>Encuesta final</h1>
      <p>1 = muy en desacuerdo · 5 = muy de acuerdo</p>
      {preguntas.map(([clave, texto]) => (
        <fieldset key={clave}>
          <legend>{texto}</legend>
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n}><input type="radio" name={clave} checked={notas[clave] === n} onChange={() => setNotas({ ...notas, [clave]: n })} /> {n}</label>
          ))}
        </fieldset>
      ))}
      <label className="ct-val-campo">¿Qué fue lo más útil?
        <textarea value={util} maxLength={1000} rows={3} onChange={(e) => setUtil(e.target.value)} />
      </label>
      <label className="ct-val-campo">¿Qué mejorarías o qué problema encontraste?
        <textarea value={mejorar} maxLength={1000} rows={3} onChange={(e) => setMejorar(e.target.value)} />
      </label>
      {aviso}
      <button type="submit" className="ct-btn ct-btn-accion" disabled={!completa || enviando}>
        {enviando ? 'Enviando…' : 'Enviar respuestas'}
      </button>
    </form>
  )
}
