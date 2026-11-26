import { useEffect, useRef } from 'react'
import { isTauri } from '@tauri-apps/api/core'
import { check } from '@tauri-apps/plugin-updater'
import { relaunch } from '@tauri-apps/plugin-process'
import { toast } from 'sonner'

import { useI18n } from '@/i18n/i18n'

// Desktop builds only. The web app has no updater plugin backend and must not
// poll GitHub releases. Tauri enforces HTTPS for the configured endpoint.
const CHECK_INTERVAL_MS = 60 * 60 * 1000

export function DesktopUpdater() {
  const { t } = useI18n()
  const tRef = useRef(t)
  tRef.current = t
  const offeredVersion = useRef<string | null>(null)

  useEffect(() => {
    if (!isTauri()) return

    let disposed = false
    const checkForUpdate = async () => {
      try {
        const update = await check()
        if (!update || disposed) return
        if (offeredVersion.current === update.version) return
        offeredVersion.current = update.version

        toast(tRef.current('update.available', { version: update.version }), {
          id: 'desktop-update',
          duration: Infinity,
          action: {
            label: tRef.current('update.install'),
            onClick: async () => {
              const id = toast.loading(tRef.current('update.installing'))
              try {
                await update.downloadAndInstall()
                toast.success(tRef.current('update.installed'), { id })
                await relaunch()
              } catch (err) {
                offeredVersion.current = null
                toast.error(tRef.current('update.failed'), { id })
                console.warn('desktop update install failed', err)
              }
            },
          },
        })
      } catch (err) {
        // Offline / no release yet / bad signature — never block the app.
        console.warn('desktop update check failed', err)
      }
    }

    void checkForUpdate()
    const timer = window.setInterval(() => void checkForUpdate(), CHECK_INTERVAL_MS)
    return () => {
      disposed = true
      window.clearInterval(timer)
    }
  }, [])

  return null
}
