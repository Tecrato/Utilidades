import time
import urllib.request
import http.client
import urllib.parse
import urllib.error
import json
import certifi
import ssl
from functools import lru_cache

from typing import Dict, Self
from http import cookiejar
from urllib.parse import quote, urlparse, unquote
from threading import Thread, Lock, local
from pathlib import Path
from ..logger import debug_print
from .responses import Response

from .errors import errors_handler, TooManyRedirecciones

DEFAULT_HEADERS: dict = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36',
    "Connection": "keep-alive",
    "Accept": "*/*",
}

default_ssl_context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH,cafile=certifi.where())
Edouard_API = 'https://tecrato.pythonanywhere.com/api'

def get(url, timeout=10, params=None, headers: dict = None) -> Response:
    """
    Retorna un Response de un url response
    
    Argumentos:
        url (str): El url el que se obtendra el response
        timeout (int, optional): El tiempo limite para la peticion. Defaults to 10.
        params (dict, optional): Los parametros para la peticion. Defaults to None.
    
    Returns:
        Response: El response
    """
    if params:
        url += '?' + urllib.parse.urlencode(params, doseq=True)
    headers = {**DEFAULT_HEADERS, **(headers if headers else {})}
    r = urllib.request.Request(url, headers=headers)
    return Response(urllib.request.urlopen(r, timeout=timeout))


def send_post(url, data: dict | None = None, timeout=10, headers: dict={}, parser='form') -> Response:
    if not headers:
        headers = DEFAULT_HEADERS
    if data and parser == 'form':
        headers = {'Content-Type': 'application/x-www-form-urlencoded',**DEFAULT_HEADERS, **(headers if headers else {})}
        data = urllib.parse.urlencode(data).encode()
    elif data and parser == 'json':
        data = json.dumps(data).encode()
        headers = {'Content-Type': 'application/json',**DEFAULT_HEADERS, **(headers if headers else {})}

    r = urllib.request.Request(url, data=data, method='POST', headers=headers)
    return Response(urllib.request.urlopen(r, timeout=timeout))

def download_file(url, timeout=10, headers: dict = None, params: dict = None, **kwargs) -> Response|http.client.HTTPResponse:
    """
    Retorna un Response de un url response
    
    Argumentos:
        url (str): El url el que se obtendra el response
        timeout (int, optional): El tiempo limite para la peticion. Defaults to 10.
        headers (dict, optional): Los headers para la peticion. Defaults to None.
        params (dict, optional): Los parametros para la peticion. Defaults to None.
        **kwargs: Argumentos adicionales para la peticion.
    
    Returns:
        Response|http.client.HTTPResponse: El response
    """
    if params:
        url += '?' + urllib.parse.urlencode(params, doseq=True)
    r = urllib.request.Request(url, headers=headers if headers else DEFAULT_HEADERS, **kwargs)
    return Response(urllib.request.urlopen(r, timeout=timeout)).data

def parse_cookies(cookies: str) -> dict:
    cookie_dict = {}
    for i in cookies.split(';'):
        cookie_dict[i.split('=')[0]] = i.split('=')[1]
    return cookie_dict

def check_update(program_name:str,version_actual:str,version_deseada='last'):
    """
    Retorna un diccionario con la version mas reciente y url del programa
    
    Argumentos:
        program_name (str): El nombre del programa
        version_actual (str): La version actual del programa
        version_deseada (str, optional): La version a verificar. Defaults to 'last'.
    
    Returns:
        dict: La version mas reciente y url del programa
    """
    resultado = get(f'{Edouard_API}/programs?program={quote(program_name)}&version={quote(version_deseada)}', timeout=30).json

    if resultado['status'] == 'error':
        return False
    version_actual = version_actual.split('.')
    version_internet = resultado['version'].split('.')
    cuenta_versiones = max(len(version_actual),len(version_internet))

    for x in range(cuenta_versiones):
        version_actual.append(0)
        version_internet.append(0)
        if int(version_internet[x]) > int(version_actual[x]):
            return {'version': resultado['version'], 'url': resultado['url']}
        elif int(version_internet[x]) < int(version_actual[x]):
            return False
    else:
        return False


@lru_cache(maxsize=1)
def contexto_por_defecto():
    return ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=certifi.where())

class _Redirecciones(urllib.request.HTTPRedirectHandler):
    """Sigue los redirects como urllib, pero apunta el camino recorrido.

    El historial va en `threading.local` porque el opener se comparte entre los
    hilos de descarga y cada uno tiene que ver solo su propia cadena.
    """

    def __init__(self, max_redirects: int = 10):
        self.max_redirections = int(max_redirects)
        self.__camino = local()

    def reiniciar(self, url_original: str|None = None) -> None:
        self.__camino.historial = []
        if url_original:
            self.__camino.historial.append(('inicio', url_original))

    def historial(self) -> list:
        return list(getattr(self.__camino, 'historial', []))

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nuevo = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nuevo is not None:
            camino = getattr(self.__camino, 'historial', None)
            if camino is not None:
                camino.append((code, nuevo.full_url))
        return nuevo


class Http_Session:
    def __init__(self, certificate_file=None, verify=True, max_redirects: int = 10):
        self.session = cookiejar.CookieJar()
        self.max_redirects: int = int(max_redirects)
        if verify and not certificate_file:
            # solo lectura: se comparte entre todas las sesiones
            self.ssl_context = contexto_por_defecto()
        else:
            # verify=False o certificado propio: contexto privado (mutarlo no afecta a los demás)
            self.ssl_context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=certifi.where())
            if not verify:
                self.ssl_context.check_hostname = False
                self.ssl_context.verify_mode = ssl.CERT_NONE
            if certificate_file:
                self.ssl_context.load_verify_locations(certificate_file)

        self.__redirecciones = _Redirecciones(self.max_redirects)
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.session),
            urllib.request.HTTPHandler(),
            urllib.request.HTTPSHandler(context=self.ssl_context),
            self.__redirecciones,
        )
        # las mismas cabeceras que usan las funciones sueltas del modulo: con un
        # 'Mozilla/5.0' pelado hay webs que devuelven un aviso en vez del archivo
        self.__headers = dict(DEFAULT_HEADERS)
        
    def get(self, url, timeout=10, headers: dict = None, params: dict = None, **kwargs) -> Response:
        if params:
            url += '?' + urllib.parse.urlencode(params, doseq=True)
        cabeceras = {**self.__headers, **(headers or {})}          # ← merge
        r = urllib.request.Request(url, headers=cabeceras, **kwargs)
        self.__redirecciones.reiniciar(url)
        try:
            respuesta = self.opener.open(r, timeout=timeout)
            return Response(respuesta, respuesta.geturl(), self.__redirecciones.historial())
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                historial = self.__redirecciones.historial() + [(e.code, url)]
                raise TooManyRedirecciones(url, historial) from e
            debug_print(e, self.__redirecciones.historial(), priority=2)
            return errors_handler(e)
        except Exception as e:
            debug_print(e, self.__redirecciones.historial(), priority=2)
            return errors_handler(e)


    def head(self, url, timeout=10, headers=None, **kwargs) -> dict:
        cabeceras = {**self.__headers, **(headers or {})}          # ← merge
        r = urllib.request.Request(url, method='HEAD', headers=cabeceras, **kwargs)
        self.__redirecciones.reiniciar(url)
        try:
            with self.opener.open(r, timeout=timeout) as resp:
                return resp.headers
        except urllib.error.HTTPError as e:
            debug_print(e, self.__redirecciones.historial(), priority=2)
            return errors_handler(e)
    
    def post(self, url, data = None, timeout=10, headers = None, parser='json', **kwargs) -> Response:
        cabeceras = dict(self.__headers)
        if headers:
            cabeceras.update(headers)
        if parser == 'form':
            cabeceras['Content-Type'] = 'application/x-www-form-urlencoded'
            data = urllib.parse.urlencode(data, doseq=True).encode('utf-8')
        elif parser == 'json':
            cabeceras['Content-Type'] = 'application/json'
            data = b"" if data is None else json.dumps(data).encode('utf-8')
        elif parser == "plain text":
            data = data.encode()
        r = urllib.request.Request(url, data=data, headers=cabeceras, method='POST', **kwargs)
        try:
            return Response(self.opener.open(r, timeout=timeout))
        except Exception as e:
            debug_print(e,priority=2)
            return errors_handler(e)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @property
    def cookies(self) -> Dict[str, str]:
        return {cookie.name: cookie.value for cookie in self.session}

    @cookies.setter
    def cookies(self, cookies: Dict[str, str]|str) -> None:
        # Set cookies from dict (simplificado)
        if isinstance(cookies, str):
            cookies = parse_cookies(cookies)
        for name, value in cookies.items():
            cookie = cookiejar.Cookie(
                version=0,
                name=name,
                value=value,
                port=None,
                port_specified=False,
                domain='',
                domain_specified=False,
                domain_initial_dot=False,
                path='/',
                path_specified=True,
                secure=False,
                expires=None,
                discard=False,
                comment=None,
                comment_url=None,
                rest={}
            )
            self.session.set_cookie(cookie)


    @property
    def headers(self) -> dict:
        return self.__headers

    @headers.setter
    def headers(self, headers: dict) -> None:
        self.__headers.update(headers)


    def copy(self) -> Self:
        nuevo = Http_Session.__new__(Http_Session)      # sin __init__
        nuevo.session = self.session
        nuevo.opener = self.opener
        nuevo.ssl_context = self.ssl_context            # se comparte
        nuevo._Http_Session__headers = dict(self._Http_Session__headers)
        nuevo.max_redirects = self.max_redirects
        nuevo._Http_Session__redirecciones = self.__redirecciones
        return nuevo

    def __del__(self):
        self.close()

    def close(self):
        """Liberar recursos de conexión"""
        self.opener.close()

class Download:
    """
    The new clas to create a download
    
    1. url: The url to download the file
    2. path: The path to save the file
    3. name: The name of the file, if not specified, it will be the name of the url
    4. threads: The number of threads to download the file, default is 4
    5. chunk_size: The size of the chunks to download the file, default is 1024
    6. progress_func: The function to call when the progress of the download changes, default is None

    Insructions to use:
     - Call the clas given 3 parameters, the url, the path and the name of the file.
     - Call the method prepare to prepare the download.
     - Call the method start to start the download.

    Warning, is experimental and not have errors watching.
    
    """
    def __init__(self,url,path,name=None, threads=4, chunk_size=1024, progress_func=None):
        self.url = url
        self.path = Path(path)
        self.size = 0
        # self.file = self.path.joinpath("./"+(name if name else url.split('/')[-1]))
        self.file = name
        self.threads = threads
        self.chunk_size = chunk_size
        self.type = None

        self.can_download = False
        self.__progress = 0
        self.is_finished = False
        self.is_canceled: bool = False
        self.resume = True

        self.list_threads_download = []
        self.thread = None
        self.write_lock = Lock()

        self.progress_func = progress_func
        self.session = Http_Session()

    def prepare(self):
        self.can_download = False

        parse = urlparse(self.url)
        
        response = self.session.head(self.url, timeout=30)
        self.headers = response
        debug_print(response)
        
        if self.headers.get('Content-Disposition'):
            self.file = self.headers.get('Content-Disposition').split('filename=')[1].strip('"')
        elif not self.file :
            self.file: str = parse.path
            self.file: str = self.file.split('/')[-1]
            self.file: str = self.file.replace('+', ' ')
            self.file: str = unquote(self.file)
        else:
            self.file = "downloaded_file"
            if self.headers.get('Content-Type'):
                self.file += "." + self.headers.get('Content-Type').split('/')[1]
            else:
                self.file += ".unknown"

        if 'bytes' not in response.get('Accept-Ranges', ''):
            self.threads = 1
            self.resume = False
    
        self.type = response.get('Content-Type', 'unknown/Nose').split(';')[0]
        if self.type in ['text/plain', 'text/html']:
            raise Exception('No paginas')
        
        self.size = int(response.get('content-length', 1))
        if self.size < self.chunk_size * self.threads:
            raise Exception('Peso muy pequeño')
        self.can_download = True
        return True
    
    def download(self):
        if not self.can_download:
            return False
        self.thread = Thread(target=self.__download,daemon=True)
        self.thread.start()
    
    def join(self, time=None):
        self.thread.join(time)

    def __download(self):
        # print(os.listdir(self.path))
        # Path(self.path).mkdir(parents=True, exist_ok=True)
        with open(self.path/self.file, 'wb') as f:
            f.truncate(self.size)

        self.list_threads_download = []
        self.progress = 0
        self.is_finished = False
        for xt in range(self.threads):
            start = xt * (self.size // self.threads)
            end = (xt + 1) * (self.size // self.threads) - 1
            if xt == self.threads - 1:  # Asegurarse de que el último hilo descargue el resto de los bytes
                end = self.size

            self.list_threads_download.append(DownloadThread(self, start, end, xt))
            self.list_threads_download[xt].start()

    def cancel(self) -> None:
        self.is_canceled = True
        for xt in self.list_threads_download:
            xt.join(1)
        self.list_threads_download: list[DownloadThread] = []


    @property
    def progress(self):
        return self.__progress
    @progress.setter
    def progress(self, value):
        self.__progress = value
        if self.progress_func is not None:
            self.progress_func(self.__progress/self.size)
        if self.__progress == self.size:
            self.is_finished = True

        
        
class DownloadThread(Thread):
    def __init__(self, downloader: Download, start: int, end: int, index: int) -> None:
        self.downloader: Download = downloader
        self.inicio: int = start
        self.end: int = end
        self.index: int = index
        self.size: int = end - start + 1
        self.progress: int = 0
        self.intentos: int = 0
        self.sleep: int = 0
        super().__init__(target=self.download, daemon=True)
    
    def download(self):
        print(f"empezo{self.index}")
        headers = {'Range': f'bytes={self.inicio+self.progress}-{self.end}','User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.90 Safari/537.36'}
        try:
            response = self.downloader.session.get(self.downloader.url, headers=headers, timeout=30)
            with open(self.downloader.path/self.downloader.file, "+rb") as file:
                seek =self.inicio+self.progress if self.downloader.resume else 0
                self.downloader.write_lock.acquire()
                file.seek(seek)
                self.downloader.write_lock.release()
                self.sleep = 0
                
                while True:
                    chunk = response.read(self.downloader.chunk_size)
                    if not chunk or self.downloader.is_canceled: # filter out keep-alive new chunks
                        break
                    self.downloader.write_lock.acquire()
                    file.write(chunk)
                    self.progress += len(chunk)
                    self.downloader.write_lock.release()
                    self.downloader.progress += len(chunk)
            response.close()
        except Exception as err:
            debug_print(f"Error de lectura en el hilo {self.index}: {err}")
            self.sleep += 1
            if self.sleep > 3:
                self.sleep = 3
            time.sleep(self.sleep)
            self.download()
