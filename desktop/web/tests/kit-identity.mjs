// Build gate only: exercise unpublished/stale local outputs without touching the real cache.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {mkdtempSync, mkdirSync, writeFileSync, symlinkSync, rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {verifyKitBuild} from '../build/kit-identity.mjs'

const fixture = mkdtempSync(join(tmpdir(), 'studio-kit-identity-'))
const cache = join(fixture, 'checkout')
try {
  mkdirSync(cache)
  const git = (...args) => execFileSync('git', ['-C', cache, ...args], {encoding:'utf8'}).trim()
  git('init', '--quiet')
  git('-c', 'user.email=fixture@invalid.local', '-c', 'user.name=Fixture', '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'fixture')
  const root = join(cache, 'web', 'packages'), entries = {}, version='1.16.0'
  for (const pkg of ['tokens','vue']) {
    const dist = join(root, pkg, 'dist'), code = '// ' + pkg + '\n'
    mkdirSync(dist, {recursive:true})
    writeFileSync(join(root, pkg, 'package.json'), JSON.stringify({name:'@zgy-ui/'+pkg, version}))
    writeFileSync(join(dist, 'index.js'), code.replace('\n','\r\n'))
    entries[pkg+'/dist/index.js'] = createHash('sha256').update(code).digest('hex')
  }
  const lock = {version, commit:git('rev-parse','HEAD'),runtimeSha256:entries}
  verifyKitBuild(cache, lock)
  const alias = join(fixture, 'checkout-alias')
  symlinkSync(cache, alias, process.platform === 'win32' ? 'junction' : 'dir')
  verifyKitBuild(alias, lock)
  assert.throws(()=>verifyKitBuild(root, lock), /checkout differs/)
  assert.throws(()=>verifyKitBuild(join(cache, '.git'), lock), /checkout differs/)
  assert.throws(()=>verifyKitBuild(cache,{...lock,commit:'0'.repeat(40)}),/checkout differs/)
  assert.throws(()=>verifyKitBuild(cache,{...lock,version:'1.0.0'}),/source version differs/)
  assert.throws(()=>verifyKitBuild(cache,{...lock,runtimeSha256:{}}),/runtime files differ/)
  writeFileSync(join(root,'vue','dist','stale.css'),'')
  assert.throws(()=>verifyKitBuild(cache,lock),/runtime files differ/)
  rmSync(join(root,'vue','dist','stale.css'))
  writeFileSync(join(root,'vue','dist','index.js'),'// stale')
  assert.throws(()=>verifyKitBuild(cache,lock),/runtime files differ/)
  rmSync(join(root,'vue','dist','index.js'))
  assert.throws(()=>verifyKitBuild(cache,lock),/runtime files differ/)
  console.log('Kit identity: clean/CRLF accepted; wrong checkout, version, count, extra, stale and missing runtime rejected')
} finally {rmSync(fixture,{recursive:true, force:true})}
