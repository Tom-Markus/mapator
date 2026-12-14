"""Ouvre index.html servi en local à côté d'un graph.json, attend le calcul du trajet par défaut,
capture l'animation de la recherche en cours puis terminée, clique deux points sur la carte,
lance la course A* contre Dijkstra, clique une consigne de la feuille de route, essaie l'itinéraire alternatif,
passe en carte des temps (propagation puis carte finie, info-bulle au survol),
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
        steps = pg.locator('#steps .stp').all_inner_texts()
        print(name, '| feuille de route :', len(steps), 'consignes ;', ' / '.join(x.replace('\n', ' ') for x in steps[:6]))
        pg.wait_for_timeout(400)
        if pg.locator('#ralt').is_visible():
            print(name, '| alternatif :', pg.inner_text('#raltt'))
            pg.click('#raltb'); pg.wait_for_timeout(200)
            print(name, '| après « Prendre celui-ci » :', pg.inner_text('#rbig'), '|', pg.inner_text('#rsub'))
            pg.screenshot(path=f'{prefix}_{name}_alternatif.png', full_page=False)
            pg.click('#raltb'); pg.wait_for_timeout(100)
        else:
            print(name, '| alternatif : aucun proposé pour ce trajet')
        # course A* contre Dijkstra
        pg.check('#race')
        pg.wait_for_timeout(1500)
        pg.screenshot(path=f'{prefix}_{name}_course.png', full_page=False)
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        pg.wait_for_timeout(200)
        print(name, '| course :', pg.inner_text('#hud').replace('\n', ' '))
        pg.screenshot(path=f'{prefix}_{name}_course_fin.png', full_page=False)
        pg.uncheck('#race')
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        # une consigne au milieu de la feuille de route
        n = pg.locator('#steps .stp').count()
        if n > 2:
            pg.locator('#steps .stp').nth(n // 2).click()
            pg.wait_for_timeout(500)
            pg.screenshot(path=f'{prefix}_{name}_consigne.png', full_page=False)
        # carte des temps
        pg.click('#mi')
        pg.wait_for_timeout(1200)
        pg.screenshot(path=f'{prefix}_{name}_temps_vague.png', full_page=False)
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        pg.wait_for_timeout(300)
        print(name, '| carte des temps :', pg.inner_text('#rbig'), '|', pg.inner_text('#rsub'), '|', pg.inner_text('#rbars').replace('\n', ' '))
        box = pg.locator('#cv').bounding_box()
        pg.mouse.move(box['x'] + box['width'] * 0.55, box['y'] + box['height'] * 0.5)
        pg.wait_for_timeout(300)
        tip = pg.locator('#tip')
        print(name, '| info-bulle :', tip.inner_text() if tip.is_visible() else '(pas de route sous le pointeur)')
        pg.screenshot(path=f'{prefix}_{name}_temps.png', full_page=False)
        pg.click('[data-lim="60"]')
        pg.wait_for_function("document.getElementById('cv').dataset.anim === 'done'", timeout=30000)
        pg.wait_for_timeout(300)
        print(name, '| carte des temps 1 h :', pg.inner_text('#rsub'))
        pg.screenshot(path=f'{prefix}_{name}_temps_1h.png', full_page=False)
        pg.click('#mr')
        pg.close()
    b.close()
srv.shutdown()
print('erreurs console :', errors or 'aucune')
