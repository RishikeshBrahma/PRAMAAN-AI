import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { MobileCapture } from '../src/features/live/MobileCapture'
import '../src/styles/tokens.css'
import '../src/styles/app.css'

function Harness() {
  const [name, setName] = useState('')
  return <main className="content stack"><h1>Capture test preview</h1>
    <MobileCapture busy={false} onFile={file => setName(file?.name ?? '')} />
    <p role="status">{name}</p>
  </main>
}
createRoot(document.getElementById('root')!).render(<Harness />)
