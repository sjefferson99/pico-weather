import asyncio
import lib.uaiohttpclient as httpclient
from json import loads
import gc
from lib.ulogging import uLogger
from config import HTTP_TIMEOUT_SECONDS, HTTPS_CA_CERT_FILE

class AsyncRequest:
    def __init__(self) -> None:
        self.log = uLogger("RestAPI")
        self.ssl_context = None
        
    async def async_make_request(self, method: str, headers: dict, url: str, data: str = "") -> dict:
        """
        Internal method for making an async request, provide the method, headers, full URL and body data.
        Returns the response data as a dict, throws an exception if the return status code is not 200 or 204
        or the request takes longer than HTTP_TIMEOUT_SECONDS.
        """
        try:
            return await asyncio.wait_for(self._request(method, headers, url, data), HTTP_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            self.log.error(f"HTTP request timed out after {HTTP_TIMEOUT_SECONDS}s: {url}")
            raise

    def get_ssl_context(self):
        """
        Build the SSL context for https requests once, verifying servers against HTTPS_CA_CERT_FILE.
        """
        if not self.ssl_context:
            if not HTTPS_CA_CERT_FILE:
                raise ValueError("HTTPS_CA_CERT_FILE must be set in config to make https requests")
            import ssl
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with open(HTTPS_CA_CERT_FILE, "rb") as f:
                context.load_verify_locations(cadata=f.read())
            self.ssl_context = context
        return self.ssl_context

    async def _request(self, method: str, headers: dict, url: str, data: str) -> dict:
        gc.collect()

        self.log.info(f"Calling URL: {url}, with method: {method}")

        request = None
        try:
            ssl_context = self.get_ssl_context() if url.startswith("https:") else None
            request = await httpclient.request(method, url, headers=headers, data=data, ssl_context=ssl_context)
            self.log.info(f"Request: {request}")
            response = await request.read()
            self.log.info(f"Response data: {response}")
            data = {}
            if response:
                data = loads(response)
                self.log.info(f"Data: {data}")
            
            if request.status == 200 or request.status == 204:
                self.log.info("Request processed sucessfully by server")
                return data
            else:
                raise ValueError(f"HTTP status code was not 200 or 204. Status code: {request.status}, HTTP response: {response}")
        except Exception as e:
            self.log.error(f"Failed to make HTTP request successfully: {url}. Exception: {e}")
            raise
        finally:
            if request:
                await request.aclose()
            gc.collect()