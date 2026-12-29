// Runs the static site's search code (demo/speech-api.js) as a page would, on a site scripts/demo.py built:
//   node speech_api.mjs SITE PATH...   prints the JSON answer to each api/Speech path
import { readFile } from "node:fs/promises"
import vm from "node:vm"

const [site, ...paths] = process.argv.slice(2)
const location = new URL("https://speech.example/speech")
const window = {
    fetch: async (url) => {
        const file = await readFile(site + new URL(url, location).pathname, "utf8").catch(() => null)
        return new Response(file, { status: file == null ? 404 : 200 })
    },
}
const document = { currentScript: { src: "https://speech.example/speech-api.js" }, addEventListener() {} }
vm.runInNewContext(await readFile(site + "/speech-api.js", "utf8"),
    { window, document, location, history: {}, URL, Response, fetch: window.fetch })
const answers = []
for (const path of paths) answers.push(await (await window.fetch("/api/Speech/" + path)).json())
console.log(JSON.stringify(answers))
