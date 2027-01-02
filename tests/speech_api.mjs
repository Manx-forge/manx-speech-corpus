// Runs the static site's search code (demo/speech-api.js) as a page would, on a site scripts/demo.py built:
//   node speech_api.mjs SITE PATH...   prints the JSON answer to each api/Speech path, and where a click on a link ("/Browse...") leads
import { readFile } from "node:fs/promises"
import vm from "node:vm"

const [site, ...paths] = process.argv.slice(2)
const location = new URL("https://speech.example/speech")
let went = location.href  // as in a browser, a link may be relative
Object.defineProperty(location, "href", { get: () => went, set: (to) => { went = new URL(to, "https://speech.example").href } })
const window = {
    fetch: async (url) => {
        const file = await readFile(site + new URL(url, location).pathname, "utf8").catch(() => null)
        return new Response(file, { status: file == null ? 404 : 200 })
    },
}
let click
const document = { currentScript: { src: "https://speech.example/speech-api.js" }, addEventListener: (_, listener) => { click = listener } }
const follow = (href) => {
    const a = { href: new URL(href, "https://speech.example").href, target: "" }
    click({ target: { closest: () => a }, button: 0, preventDefault() {}, stopImmediatePropagation() {} })
    return location.href
}
vm.runInNewContext(await readFile(site + "/speech-api.js", "utf8"),
    { window, document, location, history: {}, URL, Response, fetch: window.fetch })
const answers = []
for (const path of paths) answers.push(path.startsWith("/") ? follow(path) : await (await window.fetch("/api/Speech/" + path)).json())
console.log(JSON.stringify(answers))
