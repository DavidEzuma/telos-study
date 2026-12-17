import '@fontsource/literata/400.css'
import '@fontsource/literata/400-italic.css'
import '@fontsource/literata/600.css'
import '@fontsource/noto-serif-hebrew/400.css'
import 'dockview-react/dist/styles/dockview.css'
import './styles/tokens.css'
import './styles/app.css'
import './styles/dock.css'
import './styles/guide.css'
import './styles/phase3.css'
import './styles/phase45.css'
import { createRoot } from 'react-dom/client'
import { App } from './App'

// resolve the theme before first paint so there is no light flash in dark mode
document.documentElement.dataset.theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
createRoot(document.getElementById('root')!).render(<App />)
