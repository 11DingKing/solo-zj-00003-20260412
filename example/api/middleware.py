import time
import logging
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse


class RateLimitMiddleware:
    RATE_LIMIT = 100
    TIME_WINDOW = 60

    def __init__(self, get_response):
        self.get_response = get_response
        self.whitelist = getattr(settings, 'RATE_LIMIT_WHITELIST', [])

    def __call__(self, request):
        ip = self._get_client_ip(request)

        if ip in self.whitelist:
            return self.get_response(request)

        cache_key = f'rate_limit:{ip}'
        now = time.time()

        request_history = cache.get(cache_key, [])
        request_history = [t for t in request_history if now - t < self.TIME_WINDOW]

        if len(request_history) >= self.RATE_LIMIT:
            oldest_request = request_history[0]
            retry_after = int(self.TIME_WINDOW - (now - oldest_request))
            response = HttpResponse('Too Many Requests', status=429)
            response['Retry-After'] = retry_after
            return response

        request_history.append(now)
        cache.set(cache_key, request_history, self.TIME_WINDOW)

        return self.get_response(request)

    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR', '')
        return ip


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.logger = logging.getLogger('django.request')

    def __call__(self, request):
        start_time = time.time()
        response = self.get_response(request)
        duration = time.time() - start_time

        method = request.method
        path = request.path
        status_code = response.status_code

        log_message = f'{method} {path} {status_code} {duration:.3f}s'

        if 200 <= status_code < 300:
            self.logger.info(log_message)
        elif 400 <= status_code < 500:
            self.logger.warning(log_message)
        elif 500 <= status_code < 600:
            self.logger.error(log_message)

        return response
