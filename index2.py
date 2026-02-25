import os
import json
import requests
import urllib3

# Deshabilitar warnings de SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def pdf_valido(path):
    """Verifica si un PDF es válido revisando su header y footer"""
    try:
        with open(path, 'rb') as f:
            # Verificar header PDF
            header = f.read(5)
            if header != b'%PDF-':
                return False
            
            # Verificar footer EOF
            f.seek(0, os.SEEK_END)
            file_size = f.tell()
            
            # Leer los últimos bytes para buscar %%EOF
            if file_size < 10:
                return False
            
            f.seek(max(0, file_size - 100), os.SEEK_SET)
            tail = f.read()
            if b'%%EOF' not in tail:
                return False
            
        return True
    except Exception as e:
        print(f"    [ERROR] al validar PDF: {e}")
        return False

def reparar_pdfs_carpeta(nombre_carpeta):
    """Repara todos los PDFs dañados en una carpeta usando sus JSONs correspondientes"""
    
    if not os.path.exists(nombre_carpeta):
        print(f"[ERROR] La carpeta '{nombre_carpeta}' no existe.")
        return
    
    # Headers para las descargas
    headers_req = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    }
    
    # Configuración
    MAX_RETRIES = 4
    RETRY_DELAY = 2
    VERIFY_SSL = False
    
    import time
    
    print(f"\n{'='*60}")
    print(f"Iniciando reparación de PDFs en la carpeta: {nombre_carpeta}")
    print(f"{'='*60}\n")
    
    # Listar todos los archivos PDF
    archivos = os.listdir(nombre_carpeta)
    archivos_pdf = [f for f in archivos if f.endswith('.pdf')]
    
    if not archivos_pdf:
        print(f"[INFO] No se encontraron archivos PDF en la carpeta.")
        return
    
    print(f"[INFO] Se encontraron {len(archivos_pdf)} archivos PDF. Verificando...\n")
    
    pdfs_corruptos = []
    pdfs_validos = []
    
    # Primera pasada: identificar PDFs corruptos
    for pdf_file in archivos_pdf:
        pdf_path = os.path.join(nombre_carpeta, pdf_file)
        
        if pdf_valido(pdf_path):
            pdfs_validos.append(pdf_file)
        else:
            pdfs_corruptos.append(pdf_file)
            print(f"[CORRUPTO] {pdf_file}")
    
    print(f"\n{'='*60}")
    print(f"Resumen de validación:")
    print(f"  - PDFs válidos: {len(pdfs_validos)}")
    print(f"  - PDFs corruptos: {len(pdfs_corruptos)}")
    print(f"{'='*60}\n")
    
    if not pdfs_corruptos:
        print("[INFO] ¡Todos los PDFs están en buen estado! No hay nada que reparar.")
        return
    
    # Segunda pasada: reparar PDFs corruptos
    print(f"Iniciando reparación de {len(pdfs_corruptos)} PDFs corruptos...\n")
    
    reparados = 0
    fallidos = 0
    
    for pdf_file in pdfs_corruptos:
        pdf_path = os.path.join(nombre_carpeta, pdf_file)
        json_file = pdf_file.replace('.pdf', '.json')
        json_path = os.path.join(nombre_carpeta, json_file)
        
        print(f"[REPARANDO] {pdf_file}...")
        
        # Verificar si existe el JSON
        if not os.path.exists(json_path):
            print(f"  [ERROR] No se encontró el archivo JSON: {json_file}")
            fallidos += 1
            continue
        
        try:
            # Leer el JSON para obtener la URL del PDF
            with open(json_path, 'r', encoding='utf-8') as f:
                page_props = json.load(f)
            
            dispositivo = page_props.get('dispositivo', {})
            url_pdf = dispositivo.get('urlPDF')
            
            if not url_pdf:
                print(f"  [ERROR] No se encontró urlPDF en el JSON.")
                fallidos += 1
                continue
            
            print(f"  [INFO] URL encontrada: {url_pdf[:60]}...")
            
            # Intentar descargar el PDF con reintentos
            descarga_exitosa = False
            for intento in range(1, MAX_RETRIES + 1):
                try:
                    print(f"  [DESCARGA] Intento {intento}/{MAX_RETRIES}...")
                    pdf_resp = requests.get(url_pdf, headers=headers_req, verify=VERIFY_SSL, timeout=30)
                    
                    if pdf_resp.status_code == 200:
                        # Guardar temporalmente para validar
                        temp_path = pdf_path + '.temp'
                        with open(temp_path, 'wb') as f:
                            f.write(pdf_resp.content)
                        
                        # Validar el PDF descargado
                        if pdf_valido(temp_path):
                            # Reemplazar el PDF corrupto con el nuevo
                            os.replace(temp_path, pdf_path)
                            print(f"  [ÉXITO] PDF reparado correctamente.")
                            reparados += 1
                            descarga_exitosa = True
                            break
                        else:
                            os.remove(temp_path)
                            raise Exception("El PDF descargado también está corrupto")
                    else:
                        raise Exception(f"HTTP {pdf_resp.status_code}")
                        
                except Exception as e:
                    if intento == MAX_RETRIES:
                        print(f"  [FALLO] No se pudo reparar: {e}")
                        fallidos += 1
                    else:
                        print(f"  [REINTENTO] Error: {e}. Esperando {RETRY_DELAY}s...")
                        time.sleep(RETRY_DELAY)
            
        except Exception as e:
            print(f"  [ERROR] Error inesperado: {e}")
            fallidos += 1
        
        print()
    
    # Resumen final
    print(f"{'='*60}")
    print(f"Resumen de reparación:")
    print(f"  - PDFs reparados exitosamente: {reparados}")
    print(f"  - PDFs que no se pudieron reparar: {fallidos}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    # Cambia el nombre de la carpeta según necesites
    carpeta = "CORTE_SUPREMA_DE_JUSTICIA"
    
    reparar_pdfs_carpeta(carpeta)
    
    print("[INFO] Proceso completado.")