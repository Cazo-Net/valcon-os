// Copy the licences of the JavaScript libraries that BloodHound's web page is built from.
//
//   node licences.js OUTPUT_DIR
//
// Run it in BloodHound's source after "yarn install". LIBRARIES.txt names every library that the page
// asks for, with its version and licence. Beside it is the licence text of each one that brings a text.
const fs = require("fs")
const path = require("path")

const out = process.argv[2]
const seen = new Map()

function find(name, from) {
    for (let folder = from; ; folder = path.dirname(folder)) {
        const place = path.join(folder, "node_modules", name)
        if (fs.existsSync(path.join(place, "package.json"))) return fs.realpathSync(place)
        if (folder === path.dirname(folder)) return null    // an optional library that is not installed
    }
}

function walk(folder) {
    if (seen.has(folder)) return
    const about = JSON.parse(fs.readFileSync(path.join(folder, "package.json")))
    seen.set(folder, about)
    for (const name of Object.keys({ ...about.dependencies, ...about.peerDependencies })) {
        const place = find(name, folder)
        if (place) walk(place)
    }
}

walk(fs.realpathSync("cmd/ui"))
const lines = []
for (const [folder, about] of seen) {
    if (!folder.includes("node_modules")) continue    // BloodHound's own parts
    const licence = about.license || (about.licenses || []).map((one) => one.type).join(", ")
    if (!licence) throw new Error(`${about.name} names no licence`)
    lines.push(`${about.name} ${about.version} | ${licence.type || licence}`)
    for (const file of fs.readdirSync(folder)) {
        if (!/^(licen[sc]e|copying|notice)/i.test(file) || !fs.statSync(path.join(folder, file)).isFile()) continue
        const to = path.join(out, about.name, about.version)
        fs.mkdirSync(to, { recursive: true })
        fs.copyFileSync(path.join(folder, file), path.join(to, file))
    }
}
if (lines.length < 100) throw new Error(`Only ${lines.length} libraries found`)
fs.writeFileSync(path.join(out, "LIBRARIES.txt"), [...new Set(lines)].sort().join("\n") + "\n")
