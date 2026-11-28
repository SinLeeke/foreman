from .errors import InvalidArgument
from .queue import DEFAULT_LEASE, lease_length


class Worker:
    def __init__(self, queue, handler, *, lease_duration=DEFAULT_LEASE):
        if not callable(handler):
            raise InvalidArgument("handler must be callable")
        self.queue = queue
        self.handler = handler
        self.lease_duration = lease_length(lease_duration)

    def run_once(self):
        job = self.queue.claim(lease_duration=self.lease_duration)
        if job is None:
            return None
        try:
            self.handler(job.payload)
        except Exception:
            self.queue.nack(job.id, job.token)
        else:
            self.queue.ack(job.id, job.token)
        return job.id
