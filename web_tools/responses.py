import json
import http.client
class Response:
    def __init__(self, response: http.client.HTTPResponse, url: str|None = None, history: list|None = None):
        self.response: http.client.HTTPResponse = response
        # url final: si hubo redirecciones, la ultima; si no, la pedida
        self.url: str = url if url is not None else getattr(response, 'url', '') or ''
        # [(codigo, url), ...] con cada salto que se siguio
        self.history: list = list(history) if history else []

    def geturl(self) -> str:
        """URL final despues de seguir las redirecciones."""
        return self.url

    @property
    def final_url(self) -> str:
        return self.url

    @property
    def redirects(self) -> int:
        return len(self.history)

    @property
    def json(self) -> dict:
        return json.loads(self.response.read().decode('utf-8'))
    
    @property
    def data(self):
        return self.response.read()
    
    def read(self, bytes: int = None):
        return self.response.read(bytes or None)
    
    @property
    def headers(self):
        return self.response.headers
    
    @property
    def reason(self):
        return self.response.reason
    
    @property
    def text(self):
        return self.response.read().decode('utf-8')

    @property
    def status(self):
        return self.response.status
    
    @property
    def status_code(self):
        return self.response.getcode()

    @property
    def length(self):
        return self.response.length
    
    def __enter__(self):
        return self
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def close(self):
        self.response.close()
    def __del__(self):
        self.close()

    def __str__(self):
        return (f"Response(status_code={self.status}, url={self.url}, "
                f"redirects={len(self.history)}, reason={self.reason}, length={self.response.length})")
    def __repr__(self):
        return self.__str__()