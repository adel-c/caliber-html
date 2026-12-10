// Correctif pour ouvrir le lecteur en file:// dans Chrome.
//
// foliate-js affiche chaque chapitre dans une iframe dont l'adresse est une URL
// blob:. Quand la page est ouverte en file://, ces URL sont « blob:null/… » et
// Chrome refuse d'y faire naviguer une iframe (« Not allowed to load local
// resource »). On lit donc le contenu du blob et on le donne à l'iframe via
// srcdoc, qui hérite de l'origine de la page. Les ressources du chapitre
// (images, CSS, polices) restent des URL blob:, que Chrome accepte.
// On fait de même en http(s) : un seul chemin de code, et il évite aussi des
// erreurs intermittentes de foliate-js pendant la navigation de l'iframe.

const blobs = new Map()
const create = URL.createObjectURL.bind(URL)
const revoke = URL.revokeObjectURL.bind(URL)
URL.createObjectURL = obj => {
    const url = create(obj)
    if (obj instanceof Blob) blobs.set(url, obj)
    return url
}
URL.revokeObjectURL = url => {
    blobs.delete(url)
    revoke(url)
}

// srcdoc est toujours lu comme du HTML : on convertit le XHTML, sinon les
// balises auto-fermantes (<a id="x"/>, <div/>) casseraient la structure.
const xhtmlToHtml = text => {
    const doc = new DOMParser().parseFromString(text, 'application/xhtml+xml')
    if (doc.querySelector('parsererror')) return text
    const out = document.implementation.createHTMLDocument('')
    out.replaceChild(out.importNode(doc.documentElement, true), out.documentElement)
    return '<!DOCTYPE html>' + out.documentElement.outerHTML
}

export const setFrameSrc = (iframe, src) => {
    const blob = blobs.get(src)
    if (!blob) {
        iframe.src = src
        return
    }
    blob.text().then(text => {
        iframe.srcdoc = /xml/.test(blob.type) ? xhtmlToHtml(text) : text
    })
}
