// Build-only input check. Never loads or installs a network package.
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {readFileSync, readdirSync} from 'node:fs'
import {join} from 'node:path'

function runtimeFiles(root, prefix, hashes) {
  for (const entry of readdirSync(join(root, prefix), {withFileTypes: true})) {
    const key = prefix + '/' + entry.name
    if (entry.isDirectory()) runtimeFiles(root, key, hashes)
    else if (/\.(?:m?js|css)$/.test(entry.name)) {
      if (!entry.isFile()) throw new Error('Unexpected UI Kit runtime entry: ' + key)
      // Windows TypeScript may emit CRLF; only the line endings are normalized.
      const data = readFileSync(join(root, key), 'utf8').replaceAll('\r\n', '\n')
      hashes[key] = createHash('sha256').update(data).digest('hex')
    }
  }
}

export function verifyKitBuild(cache, lock) {
  const git = (...args) => execFileSync('git', ['-C', cache, ...args], {encoding: 'utf8'}).trim()
  // Ask Git whether -C selected the worktree root. Windows and Git may spell
  // the same directory differently (drive case, junctions or short names).
  if (git('rev-parse', '--is-inside-work-tree') !== 'true' || git('rev-parse', '--show-prefix') !== '' || git('rev-parse', 'HEAD') !== lock.commit) {
    throw new Error('UI Kit checkout differs from kit-lock.json; preserve local changes and use the pinned checkout.')
  }
  const root = join(cache, 'web', 'packages'), actual = {}
  for (const pkg of ['tokens', 'vue']) {
    const source = JSON.parse(readFileSync(join(root, pkg, 'package.json'), 'utf8'))
    if (source.name !== '@zgy-ui/' + pkg || source.version !== lock.version)
      throw new Error('UI Kit source version differs from kit-lock.json: ' + pkg)
    runtimeFiles(root, pkg + '/dist', actual)
  }
  if (!lock.runtimeSha256 || !Object.keys(actual).length ||
      Object.keys(actual).length !== Object.keys(lock.runtimeSha256).length ||
      Object.keys(actual).some(key => actual[key] !== lock.runtimeSha256[key])) {
    throw new Error('UI Kit runtime files differ from the locked build; rebuild tokens and vue from clean pinned sources using tools/build_web_studio.py.')
  }
}
