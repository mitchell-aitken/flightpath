// Used only on a static host such as GitHub Pages, where there is no Python server.
// It runs the app's own app.py and shortest_dist.py in the browser with Pyodide,
// so every route is computed by exactly the same code as `python app.py`.
importScripts('https://cdn.jsdelivr.net/pyodide/v0.29.5/full/pyodide.js');

const ready = (async function () {
    const pyodide = await loadPyodide();
    await pyodide.loadPackage(['numpy', 'lxml', 'requests', 'micropip']);
    await pyodide.pyimport('micropip').install(['flask', 'python-dotenv']);
    for (const name of ['app.py', 'shortest_dist.py']) {
        pyodide.FS.writeFile(name, await (await fetch(name)).text());
    }
    pyodide.runPython(`
import io, json, sys
sys.path.insert(0, '.')
import app

def handle_upload(fields_json, file_name, file_bytes):
    form = json.loads(fields_json)
    form['file'] = (io.BytesIO(file_bytes.to_py()), file_name)
    response = app.app.test_client().post('/upload', data=form)
    return [response.status_code, response.get_data(as_text=True)]
`);
    return pyodide.globals.get('handle_upload');
})();

self.onmessage = async function (event) {
    let status = 500;
    let body;
    try {
        const handleUpload = await ready;
        [status, body] = handleUpload(JSON.stringify(event.data.fields), event.data.name, event.data.bytes).toJs();
    } catch (error) {
        body = JSON.stringify({ error: 'Could not run the route optimizer in this browser: ' + error.message });
    }
    self.postMessage({ status: status, body: body });
};
