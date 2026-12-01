from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Any
import boto3
from boto3.dynamodb.conditions import Attr
from settings import settings

def _resource():
    return boto3.resource(
        "dynamodb",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )

def _guests():
    return _resource().Table("Hotel_Guests")

def _reservations():
    return _resource().Table("Hotel_Reservations")

def _to_plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, list):
        return [_to_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_plain(v) for k, v in value.items()}
    return value

class HotelRepository:
    def get_guest(self, guest_name: str) -> dict[str, Any] | None:
        item = _guests().get_item(Key={"guestName": guest_name.strip()}).get("Item")
        if not item:
            return None
        return {
            "guestName": item["guestName"],
            "dob": item["dob"],
            "loyaltyTier": item.get("loyaltyTier"),
            "phoneNumber": item.get("phoneNumber"),
            "email": item.get("email"),
            "preferredLanguage": item.get("preferredLanguage"),
            "preferredBedType": item.get("preferredBedType"),
            "preferredView": item.get("preferredView"),
            "vipFlag": bool(item.get("vipFlag", False)),
        }

    def list_reservations_for_guest(self, guest_name: str) -> list[dict[str, Any]]:
        items = _reservations().scan(
            FilterExpression=Attr("guestName").eq(guest_name.strip())
        ).get("Items", [])
        mapped = [self._reservation_from_item(item) for item in items]
        mapped.sort(key=lambda x: x.get("checkInDate") or "")
        return mapped

    def get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        item = (
            _reservations()
            .get_item(Key={"reservationId": reservation_id.strip()})
            .get("Item")
        )
        if not item:
            return None
        return self._reservation_from_item(item)

    def update_reservation(
        self,
        reservation_id: str,
        new_room_type: str | None = None,
        new_special_request: str | None = None,
    ) -> dict[str, Any]:
        current = self.get_reservation(reservation_id)
        if not current:
            return {"error": f"Reservation `{reservation_id}` not found."}
        if not current.get("allowVoiceAgentChanges", True):
            return {
                "error": "This reservation cannot be changed by the voice agent."
            }

        room_type = new_room_type or current["roomType"]
        requests = list(current.get("specialRequests") or [])
        if new_special_request:
            requests.append(new_special_request)

        _reservations().update_item(
            Key={"reservationId": reservation_id.strip()},
            UpdateExpression="SET roomType = :rt, specialRequests = :sr",
            ExpressionAttributeValues={":rt": room_type, ":sr": requests},
        )
        return {
            "success": True,
            "updatedReservation": self.get_reservation(reservation_id),
        }

    def split_upcoming_and_past(
        self, reservations: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        today = date.today().isoformat()
        upcoming, past = [], []
        for item in reservations:
            if (
                item.get("checkOutDate", "") >= today
                and item.get("status") in {"Confirmed", "CheckedIn"}
            ):
                upcoming.append(item)
            else:
                past.append(item)
        upcoming.sort(key=lambda x: x.get("checkInDate", ""))
        return upcoming, past

    @staticmethod
    def _reservation_from_item(item: dict[str, Any]) -> dict[str, Any]:
        plain = _to_plain(item)
        return {
            "reservationId": plain["reservationId"],
            "guestName": plain["guestName"],
            "roomNumber": plain.get("roomNumber"),
            "roomType": plain.get("roomType"),
            "checkInDate": plain.get("checkInDate"),
            "checkOutDate": plain.get("checkOutDate"),
            "status": plain.get("status"),
            "paymentStatus": plain.get("paymentStatus"),
            "balanceDue": plain.get("balanceDue"),
            "bookingChannel": plain.get("bookingChannel"),
            "specialRequests": plain.get("specialRequests") or [],
            "eligibleForLateCheckout": bool(
                plain.get("eligibleForLateCheckout", False)
            ),
            "allowVoiceAgentChanges": bool(
                plain.get("allowVoiceAgentChanges", True)
            ),
        }
