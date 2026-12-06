import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import Validacion from './Validacion.jsx'
import './styles.css'

// El modo de validación solo se activa con un enlace del tipo ?p=P01.
const tokenLti = new URLSearchParams(window.location.search).get('lti')
const codigo = (new URLSearchParams(window.location.search).get('p') || '').toUpperCase()

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {/^[PT]\d{2}$/.test(codigo) ? <Validacion codigo={codigo} /> : <App ltiToken={tokenLti} />}
  </React.StrictMode>,
)
