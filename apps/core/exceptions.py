from rest_framework.views import exception_handler
from rest_framework.exceptions import APIException
from rest_framework import status


class FairBetException(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = 'Error en FairBet Lab'
    default_code = 'fairbet_error'


class InsufficientFundsError(FairBetException):
    default_detail = 'Saldo insuficiente para realizar esta operación'
    default_code = 'insufficient_funds'


class InvalidBetAmountError(FairBetException):
    default_detail = 'El monto de la apuesta está fuera de los límites permitidos'
    default_code = 'invalid_bet_amount'


class EventNotFoundError(FairBetException):
    default_detail = 'Evento no encontrado'
    default_code = 'event_not_found'


class EventAlreadyStartedError(FairBetException):
    default_detail = 'El evento ya ha comenzado'
    default_code = 'event_already_started'


class InvalidMarketError(FairBetException):
    default_detail = 'Mercado no válido para este evento'
    default_code = 'invalid_market'


class AccountNotVerifiedError(FairBetException):
    default_detail = 'Tu cuenta debe estar verificada para realizar apuestas'
    default_code = 'account_not_verified'


class AccountBlockedError(FairBetException):
    default_detail = 'Tu cuenta está bloqueada'
    default_code = 'account_blocked'


class SelfExcludedError(FairBetException):
    default_detail = 'Tu cuenta está en período de autoexclusión'
    default_code = 'self_excluded'


class OddsChangedError(FairBetException):
    default_detail = 'La cuota ha cambiado. Por favor reconfirma tu apuesta'
    default_code = 'odds_changed'


class DuplicateBetError(FairBetException):
    default_detail = 'Ya has realizado esta apuesta anteriormente'
    default_code = 'duplicate_bet'


class InvalidSelectionError(FairBetException):
    default_detail = 'Selección inválida para esta apuesta combinada'
    default_code = 'invalid_selection'


class DepositLimitExceededError(FairBetException):
    default_detail = 'Has excedido tu límite de depósito'
    default_code = 'deposit_limit_exceeded'


class LimitIncreaseCooldownError(FairBetException):
    default_detail = 'Debes esperar 24 horas para aumentar tu límite de depósito'
    default_code = 'limit_cooldown'


class CashoutNotAvailableError(FairBetException):
    default_detail = 'Cash-out no disponible para esta apuesta'
    default_code = 'cashout_not_available'


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        response.data['code'] = getattr(exc, 'default_code', 'error')
    return response