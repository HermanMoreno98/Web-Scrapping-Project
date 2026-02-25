import os
import json
import re
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import urllib3

# Deshabilitar warnings de SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def descargar_resoluciones_peruano(entidad_id, nombre_entidad, fecha_ini, fecha_fin):
    # Crear carpeta destino
    carpeta_destino = nombre_entidad.replace(" ", "_")
    os.makedirs(carpeta_destino, exist_ok=True)
    
    base_url = "https://busquedas.elperuano.pe"
    
    # Headers rápidos para las descargas individuales con requests
    headers_req = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    }

    # Configuración de reintentos y SSL
    MAX_RETRIES = 4
    RETRY_DELAY = 2  # segundos
    VERIFY_SSL = False  # Cambia a True si quieres forzar verificación SSL

    import time

    bitacora_path = os.path.join(carpeta_destino, 'bitacora.json')
    start = 0
    # Leer bitácora si existe
    if os.path.exists(bitacora_path):
        try:
            with open(bitacora_path, 'r', encoding='utf-8') as f:
                bitacora = json.load(f)
            start = bitacora.get('ultimo_offset', 0)
            print(f"[BITÁCORA] Retomando desde offset (start): {start}")
        except Exception as e:
            print(f"[BITÁCORA] Error al leer bitacora.json: {e}. Se inicia desde cero.")
    paso_paginacion = 10 
    ids_procesados = set()
    
    # Contador de páginas vacías consecutivas
    paginas_vacias_consecutivas = 0
    MAX_PAGINAS_VACIAS = 5  # Si encuentra 5 páginas vacías seguidas, termina
    
    # Cargar IDs ya descargados previamente
    if os.path.exists(carpeta_destino):
        archivos_json = [f for f in os.listdir(carpeta_destino) if f.endswith('.json') and f != 'bitacora.json']
        for archivo in archivos_json:
            doc_id = archivo.replace('.json', '')
            ids_procesados.add(doc_id)
        if ids_procesados:
            print(f"[BITÁCORA] Se cargaron {len(ids_procesados)} documentos ya descargados.")
    
    print(f"Iniciando descarga masiva con navegador automatizado para: {nombre_entidad}")
    print(f"Rango de fechas: {fecha_ini} - {fecha_fin}")
    
    # Iniciamos el navegador invisible
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        while True:
            print(f"\n--- Explorando página web con offset (start): {start} ---")
            search_url = f"{base_url}/?start={start}&fechaIni={fecha_ini}&fechaFin={fecha_fin}&tipoDispositivo=&entidad={entidad_id}&tipoPublicacion=NL"
            
            # 1. Navegamos a la web con reintentos
            navegacion_exitosa = False
            for intento_nav in range(1, MAX_RETRIES+1):
                try:
                    page.goto(search_url, timeout=30000)
                    navegacion_exitosa = True
                    break
                except Exception as e:
                    if intento_nav == MAX_RETRIES:
                        print(f"[ERROR] No se pudo cargar la página tras {MAX_RETRIES} intentos: {e}")
                        print("Guardando progreso y terminando...")
                        try:
                            with open(bitacora_path, 'w', encoding='utf-8') as f:
                                json.dump({'ultimo_offset': start}, f, ensure_ascii=False, indent=4)
                        except:
                            pass
                        browser.close()
                        return
                    else:
                        print(f"  [Reintento navegación {intento_nav}/{MAX_RETRIES}] Error: {e}. Esperando {RETRY_DELAY}s...")
                        time.sleep(RETRY_DELAY)
            
            if not navegacion_exitosa:
                break
            
            # 2. ESPERAMOS a que el Javascript renderice los resultados en pantalla
            try:
                # Esperamos hasta 8 segundos a que aparezca al menos un enlace a un documento
                page.wait_for_selector("a[href*='/dispositivo/NL/']", timeout=8000)
            except Exception:
                # Si pasa el tiempo y no cargan, significa que llegamos a una página vacía (final)
                pass
            
            # 3. Extraemos el código fuente de la página YA renderizada
            html_content = page.content()
            
            # Capturamos los IDs del código HTML final (Ej: 2488291-1)
            doc_ids_encontrados = re.findall(r'/dispositivo/NL/(\d{6,8}-\d+)', html_content)
            
            # Filtramos duplicados
            doc_ids_unicos = list(dict.fromkeys(doc_ids_encontrados))
            nuevos_ids = [d for d in doc_ids_unicos if d not in ids_procesados]
            
            # Si no hay documentos en la página
            if not doc_ids_encontrados:
                paginas_vacias_consecutivas += 1
                print(f"No se encontraron documentos en esta página. Páginas vacías consecutivas: {paginas_vacias_consecutivas}/{MAX_PAGINAS_VACIAS}")
                
                if paginas_vacias_consecutivas >= MAX_PAGINAS_VACIAS:
                    print(f"Se encontraron {MAX_PAGINAS_VACIAS} páginas vacías consecutivas. Finalizando con éxito.")
                    # Guardar bitácora final
                    try:
                        with open(bitacora_path, 'w', encoding='utf-8') as f:
                            json.dump({'ultimo_offset': start}, f, ensure_ascii=False, indent=4)
                    except Exception as e:
                        print(f"[BITÁCORA] Error al guardar bitacora.json: {e}")
                    break
                else:
                    # Continuar al siguiente offset
                    start += paso_paginacion
                    try:
                        with open(bitacora_path, 'w', encoding='utf-8') as f:
                            json.dump({'ultimo_offset': start}, f, ensure_ascii=False, indent=4)
                    except Exception as e:
                        print(f"[BITÁCORA] Error al guardar bitacora.json: {e}")
                    continue
            
            # Resetear el contador de páginas vacías si se encontraron documentos
            paginas_vacias_consecutivas = 0
            
            # Si todos los documentos ya fueron descargados, continuamos al siguiente offset
            if not nuevos_ids:
                print(f"-> Todos los {len(doc_ids_unicos)} documentos de esta vista ya fueron descargados. Continuando al siguiente offset...")
                start += paso_paginacion
                # Guardar bitácora
                try:
                    with open(bitacora_path, 'w', encoding='utf-8') as f:
                        json.dump({'ultimo_offset': start}, f, ensure_ascii=False, indent=4)
                except Exception as e:
                    print(f"[BITÁCORA] Error al guardar bitacora.json: {e}")
                continue
                
            print(f"-> Se extrajeron {len(nuevos_ids)} documentos nuevos en esta vista.")
            
            # 4. Procesar y descargar usando requests (por velocidad)
            for doc_id in nuevos_ids:
                ids_procesados.add(doc_id)
                doc_url = f"{base_url}/dispositivo/NL/{doc_id}"
                
                ruta_pdf = os.path.join(carpeta_destino, f"{doc_id}.pdf")
                ruta_json = os.path.join(carpeta_destino, f"{doc_id}.json")
                
                if os.path.exists(ruta_pdf) and os.path.exists(ruta_json):
                    print(f"  [SALTADO] El documento {doc_id} ya existe.")
                    continue
                    
                print(f"  Descargando metadatos y PDF del ID: {doc_id}...")
                
                try:
                    # Reintentos para metadatos (HTML/JSON)
                    for intento in range(1, MAX_RETRIES+1):
                        try:
                            doc_resp = requests.get(doc_url, headers=headers_req, verify=VERIFY_SSL, timeout=15)
                            doc_soup = BeautifulSoup(doc_resp.text, 'html.parser')
                            next_doc_script = doc_soup.find("script", id="__NEXT_DATA__")
                            if next_doc_script:
                                doc_json = json.loads(next_doc_script.text)
                                page_props = doc_json.get('props', {}).get('pageProps', {})
                                dispositivo = page_props.get('dispositivo', {})
                                url_pdf = dispositivo.get('urlPDF')
                                break
                            else:
                                raise Exception("No se encontró el script de metadatos.")
                        except Exception as e:
                            if intento == MAX_RETRIES:
                                raise
                            print(f"      [Reintento {intento}/{MAX_RETRIES} metadatos] Error: {e}. Esperando {RETRY_DELAY}s...")
                            time.sleep(RETRY_DELAY)

                    if url_pdf:
                        # Reintentos para PDF
                        for intento in range(1, MAX_RETRIES+1):
                            try:
                                pdf_resp = requests.get(url_pdf, headers=headers_req, verify=VERIFY_SSL, timeout=30)
                                with open(ruta_pdf, 'wb') as f:
                                    f.write(pdf_resp.content)
                                break
                            except Exception as e:
                                if intento == MAX_RETRIES:
                                    raise
                                print(f"      [Reintento {intento}/{MAX_RETRIES} PDF] Error: {e}. Esperando {RETRY_DELAY}s...")
                                time.sleep(RETRY_DELAY)

                        with open(ruta_json, 'w', encoding='utf-8') as f:
                            json.dump(page_props, f, ensure_ascii=False, indent=4)
                        print(f"    -> [ÉXITO] Guardados PDF y JSON para {doc_id}")
                    else:
                        print(f"    -> [AVISO] El documento no contiene URL de PDF.")
                except Exception as e:
                    print(f"    [ERROR] Inesperado al procesar {doc_id}: {e}")
                
            # Avanzamos al siguiente bloque de resultados
            start += paso_paginacion
            # Guardar bitácora solo si hubo resultados
            try:
                with open(bitacora_path, 'w', encoding='utf-8') as f:
                    json.dump({'ultimo_offset': start}, f, ensure_ascii=False, indent=4)
            except Exception as e:
                print(f"[BITÁCORA] Error al guardar bitacora.json: {e}")
            
        # Cerramos el navegador de Playwright al terminar
        browser.close()
        
    print(f"\n¡Proceso completado! Se revisaron y guardaron datos en la carpeta '{carpeta_destino}'.")

# ==========================================
# CONFIGURACIÓN
# ==========================================
if __name__ == "__main__":
    descargar_resoluciones_peruano("2091", "CORTES SUPERIORES DE JUSTICIA", "20000101", "20260225")


# 1988: ONPE
# 1993: TRIBUNAL CONSTITUCIONAL
# 1989: RENIEC
# 2089: CONSEJO EJECUTIVO DEL PODER JUDICIAL
# 2090: CORTE SUPREMA DE JUSTICIA
# 2091: CORTES SUPERIORES DE JUSTICIA
# 1986: JURADO NACIONAL DE ELECCIONES
# 9196: JURADO ELECTORAL ESPECIAL