"""Keep a managed thread's browser handoff outside durable tool arguments."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from time import monotonic
from urllib.parse import parse_qsl, urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from jarvis._stream import read_body
from jarvis.agent_tools import (
    MCP_CALLBACK_OPERATIONS,
    ManagedTarget,
    ReviewActionField,
    ReviewActionForm,
    ReviewAvailableAction,
)
from jarvis.home_pages import HOME_ORIGIN

_MAX_ADDRESS = 16_384


@dataclass(slots=True, repr=False)
class _Offer:
    actor: ManagedTarget
    epoch: UUID
    operation: str
    target: str
    url: str
    label: str
    expires: float
    callback: str | None = None
    reference: UUID | None = None
    sending: UUID | None = None


def _web_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return bool(
            parts.scheme in {"http", "https"}
            and parts.hostname
            and parts.username is None
            and parts.password is None
            and not any(ord(c) < 32 or ord(c) == 127 for c in url)
        )
    except ValueError:
        return False


class McpCallbacks:
    def __init__(self) -> None:
        self._offers: dict[UUID, _Offer] = {}

    def _expire(self) -> None:
        now = monotonic()
        for key, offer in list(self._offers.items()):
            if offer.expires <= now:
                del self._offers[key]

    def offers(
        self,
        actor: ManagedTarget,
        epoch: UUID,
        actions: tuple[ReviewAvailableAction, ...],
    ) -> tuple[ReviewAvailableAction, ...]:
        self._expire()
        prior = {
            (offer.operation, offer.target, offer.url): key
            for key, offer in self._offers.items()
            if offer.actor == actor and offer.epoch == epoch
        }
        active: set[UUID] = set()
        projected: list[ReviewAvailableAction] = []
        for action in actions:
            if action.operation not in MCP_CALLBACK_OPERATIONS:
                projected.append(action)
                continue
            url = action.current
            if not action.target or not url or action.reason or not _web_link(url):
                projected.append(
                    action.model_copy(
                        update={
                            "current": None,
                            "forms": (),
                            "reason": action.reason or "sign-in link unavailable",
                        }
                    )
                )
                continue
            key = prior.get((action.operation, action.target, url))
            if key is None:
                key = uuid4()
                self._offers[key] = _Offer(
                    actor,
                    epoch,
                    action.operation,
                    action.target,
                    url,
                    action.label or "mcp sign-in",
                    0,
                )
            offer = self._offers[key]
            # Refreshing a live offer renews its private page. Native expiry is
            # still decided by the original signed session at completion.
            offer.expires = monotonic() + 900
            active.add(key)
            forms: tuple[ReviewActionForm, ...] = ()
            if offer.reference is not None and offer.sending is None:
                field = ReviewActionField(
                    key="callbackRef",
                    label="Private callback",
                    kind="choice",
                    required=True,
                    choices=(str(offer.reference),),
                )
                forms = (ReviewActionForm(fields=(field,)),)
            projected.append(
                action.model_copy(
                    update={
                        "current": f"{HOME_ORIGIN}/mcp-sign-in/{key}",
                        "scope": (
                            "Open the private sign-in page. After pasting there, "
                            "refresh agent.info and submit the offered callbackRef."
                        ),
                        "forms": forms,
                    }
                )
            )
        for key, offer in list(self._offers.items()):
            if offer.actor.ref == actor.ref and key not in active:
                del self._offers[key]
        return tuple(projected)

    def _get(self, key: UUID) -> _Offer:
        self._expire()
        if key not in self._offers:
            raise HTTPException(410, "sign-in page expired; refresh agent.info")
        return self._offers[key]

    def reserve(
        self,
        actor: ManagedTarget,
        epoch: UUID,
        operation: str,
        target: str | None,
        reference: UUID | None,
        action_id: UUID,
    ) -> tuple[UUID, str] | None:
        self._expire()
        for key, offer in self._offers.items():
            if (
                offer.sending is None
                and offer.callback is not None
                and (
                    offer.reference,
                    offer.actor,
                    offer.epoch,
                    offer.operation,
                    offer.target,
                )
                == (reference, actor, epoch, operation, target)
            ):
                offer.sending = action_id
                return key, offer.callback
        return None

    def settle(self, key: UUID, action_id: UUID, *, not_sent: bool) -> None:
        offer = self._offers.get(key)
        if offer is None or offer.sending != action_id:
            return
        if not_sent:
            offer.sending = None
        else:
            del self._offers[key]

    def router(self) -> APIRouter:
        router = APIRouter()
        headers = {
            "Content-Security-Policy": (
                "default-src 'none'; form-action 'self'; "
                "frame-ancestors 'none'; base-uri 'none'"
            )
        }

        async def open_offer(key: UUID) -> HTMLResponse:
            offer = self._get(key)
            return HTMLResponse(
                '<!doctype html><meta charset="utf-8"><title>mcp sign-in</title>'
                f"<h1>{escape(offer.label)}</h1>"
                f'<p><a href="{escape(offer.url, quote=True)}" target="_blank" '
                'rel="noopener noreferrer">open sign-in</a></p>'
                '<form method="post" autocomplete="off"><label>final browser address '
                '<input name="callbackUrl" type="password" required autocomplete="off">'
                "</label> <button>return address to jarvis</button></form>",
                headers=headers,
            )

        async def paste(key: UUID, request: Request) -> HTMLResponse:
            if request.headers.get("content-type", "").partition(";")[0] != (
                "application/x-www-form-urlencoded"
            ):
                raise HTTPException(415, "expected a browser form")
            data = await read_body(
                request.stream(), 12 * _MAX_ADDRESS + 16, HTTPException(413)
            )
            try:
                [(name, callback)] = parse_qsl(
                    data.decode(),
                    keep_blank_values=True,
                    strict_parsing=True,
                    max_num_fields=1,
                    errors="strict",
                )
            except (UnicodeError, ValueError):
                raise HTTPException(422, "expected the final browser address") from None
            callback = callback.strip()
            if name != "callbackUrl" or not 1 <= len(callback) <= _MAX_ADDRESS:
                raise HTTPException(422, "expected the final browser address")
            offer = self._get(key)
            if offer.sending is not None:
                raise HTTPException(409, "this callback is being submitted")
            if offer.callback != callback:
                offer.reference = uuid4()
                offer.callback = callback
            return HTMLResponse(
                "<title>mcp sign-in</title><p>address received. "
                "return to jarvis to finish signing in.</p>",
                headers=headers,
            )

        path = "/mcp-sign-in/{key}"
        router.add_api_route(
            path, open_offer, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(path, paste, methods=["POST"], response_class=HTMLResponse)
        return router
