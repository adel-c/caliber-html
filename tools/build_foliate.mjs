// Reconstruit templates/reader/vendor/foliate.min.js à partir de foliate-js.
//
//   git clone --depth 1 https://github.com/johnfactotum/foliate-js /tmp/foliate-js
//   npm i --no-save esbuild
//   node tools/build_foliate.mjs /tmp/foliate-js
//
// foliate-js est fait de modules ES, que Chrome refuse de charger quand la page
// est ouverte en file:// : on l'assemble donc en un seul script classique.
// Seul l'EPUB est gardé : les autres formats sont remplacés par un module vide.
// Un correctif (foliate_file_protocol.js) permet l'ouverture en file:// dans Chrome.
import { build } from 'esbuild'
import { execSync } from 'node:child_process'
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const src = resolve(process.argv[2] || 'foliate-js')
const out = resolve(import.meta.dirname, '../templates/reader/vendor')
const fix = resolve(import.meta.dirname, 'foliate_file_protocol.js')
// Chargement des chapitres dans l'iframe : passe par setFrameSrc (voir fix).
const patches = {
  'paginator.js': [
    ['this.#iframe.src = src', 'setFrameSrc(this.#iframe, src)'],
    // Bugs de foliate-js (intermittents) : un redimensionnement peut recalculer
    // les colonnes d'un chapitre dont le document n'est pas (ou plus) là.
    ['    render(layout) {\n        if (!layout) return\n',
     '    render(layout) {\n        if (!layout || !this.document?.body) return\n'],
    // Idem pour le calcul de la zone visible, déclenché après un défilement.
    ['    #afterScroll(reason) {\n',
     '    #afterScroll(reason) {\n        if (!this.#view?.document?.body) return\n'],
  ],
  'fixed-layout.js': [['iframe.src = src', 'setFrameSrc(iframe, src)']],
}
const stub = /\/(pdf|mobi|fb2|comic-book|tts|vendor\/fflate)\.js$/

await build({
  stdin: { contents: "import './view.js'", resolveDir: src },
  bundle: true, format: 'iife', minify: true, target: 'es2022',
  legalComments: 'inline', outfile: `${out}/foliate.min.js`,
  plugins: [{ name: 'epub-only', setup(b) {
    b.onResolve({ filter: /.*/ }, a => {
      const p = resolve(a.resolveDir, a.path)
      if (stub.test(p)) return { path: p, namespace: 'stub' }
    })
    b.onLoad({ filter: /.*/, namespace: 'stub' }, () => ({ contents: 'export {}' }))
    b.onLoad({ filter: /(paginator|fixed-layout)\.js$/ }, a => {
      let code = readFileSync(a.path, 'utf8')
      for (const [from, to] of patches[a.path.split('/').pop()]) {
        if (code.split(from).length !== 2)
          throw new Error(`${a.path} : « ${from} » introuvable, foliate-js a changé`)
        code = code.replace(from, to)
      }
      code = `import { setFrameSrc } from ${JSON.stringify(fix)}\n` + code
      return { contents: code, loader: 'js', resolveDir: src }
    })
  } }],
})
copyFileSync(`${src}/LICENSE`, `${out}/LICENSE-foliate-js`)
const rev = execSync('git rev-parse HEAD', { cwd: src }).toString().trim()
writeFileSync(`${out}/VERSION`, `foliate-js commit ${rev}\n` +
  'assemblé par tools/build_foliate.mjs (EPUB uniquement, correctifs file:// et colonnes)\n')
console.log('OK :', `${out}/foliate.min.js`)
