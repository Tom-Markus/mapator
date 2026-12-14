"""Ouvre index.html servi en local à côté d'un graph.json, attend le calcul du trajet par défaut,
capture l'animation de la recherche en cours puis terminée, clique deux points sur la carte,
et enregistre des captures + les erreurs de console.
Usage : python3 check_page.py <dossier contenant index.html et graph.json> <préfixe des captures>"""
import sys, threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright

root, prefix = sys.argv[1], sys.argv[2]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass
handler = functools.partial(Quiet, directory=root)
srv = socketserver.TCPServer(('127.0.0.1', 0), handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, vp, scheme in [('bureau', {'width': 1280, 'height': 800}, 'light'),
                             ('mobile', {'width': 390, 'height': 844}, 'dark')]:
        pg = b.new_page(viewport=vp, color_scheme=scheme)
        pg.on('console', lambda m: m.type == 'error' and errors.append(f'{name}: {m.text}'))
        pg.on('pageerror', lambda e: errors.append(f'{name}: {e}'))
        # les polices Google ne sont pas joignables ici : on coupe la requête pour ne pas attendre
        pg.route('**/fonts.*/**', lambda r: r.abort())
        pg.goto(f'http://127.0.0.1:{port}/index.html')
        pg.wait_for_function("document.getElementById('load').style.display === 'none'", timeout=120000)
        pg.wait_for_function("/\\d/.test(document.getElementById('rbig').textContent)", timeout=60000)
        anim = pg.evaluate("document.getElementById('cv').dataset.anim")
        if anim == 'run':
            pg.wait_for_timeout(700)
            pg.screenshot(path=f'{prefix}_{name}_recherche.png', full_page=False)
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        pg.wait_for_timeout(200)
        print(name, '| animation :', 'vue en cours puis terminée' if anim == 'run' else 'aucune (' + str(anim) + ')')
        print(name, '| trajet par défaut :', pg.inner_text('#rbig'), '|', pg.inner_text('#rsub'),
              '|', pg.inner_text('#rstats').replace('\n', ' '))
        pg.screenshot(path=f'{prefix}_{name}_defaut.png', full_page=False)
        # clic : A puis B sur la carte
        box = pg.locator('#cv').bounding_box()
        pg.click('#pa')
        pg.mouse.click(box['x'] + box['width'] * 0.3, box['y'] + box['height'] * 0.35)
        pg.mouse.click(box['x'] + box['width'] * 0.7, box['y'] + box['height'] * 0.7)
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        pg.wait_for_timeout(200)
        print(name, '| trajet cliqué :', pg.inner_text('#rbig'), '|', pg.inner_text('#rsub'),
              '|', pg.inner_text('#rbars').replace('\n', ' '))
        pg.screenshot(path=f'{prefix}_{name}_clic.png', full_page=False)
        pg.close()
    b.close()
srv.shutdown()
print('erreurs console :', errors or 'aucune')
