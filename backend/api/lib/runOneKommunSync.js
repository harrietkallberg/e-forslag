/**
 * Spawn sync-proposals for one Kommun (staged connect).
 */

import { spawn } from 'node:child_process'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const BACKEND_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

/**
 * @param {{ pythonCommand?: string, backendDir?: string, extraEnv?: Record<string, string> }} [options]
 */
export function createOneKommunSyncRunner({
  pythonCommand = process.env.PYTHON || 'python',
  backendDir = BACKEND_DIR,
  extraEnv = {},
} = {}) {
  return {
    run(safeName) {
      return new Promise((resolve, reject) => {
        const child = spawn(pythonCommand, ['-m', 'jobs.sync_proposals'], {
          cwd: backendDir,
          env: {
            ...process.env,
            ...extraEnv,
            MUNICIPALITY_SAFE_NAME: safeName,
            SYNC_FORCE_IN_SYSTEM: '1',
          },
          stdio: ['ignore', 'pipe', 'pipe'],
        })

        let stderr = ''
        child.stderr.on('data', (chunk) => {
          stderr += String(chunk)
        })
        child.on('error', reject)
        child.on('close', (code) => {
          // SYNC_FORCE_IN_SYSTEM makes archived/detail fetch errors fail the job
          // (non-zero exit) instead of softening, so exit 0 is a complete sync.
          if (code === 0) {
            resolve()
            return
          }
          reject(new Error(stderr.trim() || `sync exited with code ${code}`))
        })
      })
    },
  }
}
