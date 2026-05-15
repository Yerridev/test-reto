import re
from datetime import date, timedelta
from django.core.exceptions import ValidationError


def validate_peruvian_dni(dni: str) -> bool:
    if not dni or len(dni) != 8:
        return False
    if not dni.isdigit():
        return False

    coefficients = [5, 4, 3, 2, 7, 6, 3, 2]
    digits = [int(d) for d in dni]
    expected_check_digit = digits[7]

    total = sum(c * d for c, d in zip(coefficients, digits))
    remainder = total % 11
    computed_check = 11 - remainder

    if computed_check == 10:
        computed_check = 0
    elif computed_check == 11:
        computed_check = 1

    return computed_check == expected_check_digit


def validate_age(birth_date: date, min_age: int = 18) -> bool:
    today = date.today()
    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    return age >= min_age


def validate_birth_date(value: date):
    if value > date.today():
        raise ValidationError('La fecha de nacimiento no puede ser futura')
    min_date = date.today() - timedelta(days=120*365)
    if value < min_date:
        raise ValidationError('La fecha de nacimiento no es válida')
    if not validate_age(value):
        raise ValidationError('Debes ser mayor de 18 años para registrarte')


def validate_decimal_amount(value, min_value=None, max_value=None, decimal_places=4):
    from decimal import Decimal, InvalidOperation
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValidationError('Monto inválido')

    if min_value is not None and amount < Decimal(str(min_value)):
        raise ValidationError(f'El monto debe ser al menos {min_value}')
    if max_value is not None and amount > Decimal(str(max_value)):
        raise ValidationError(f'El monto no puede exceder {max_value}')

    quantized = amount.quantize(Decimal('0.0001'))
    if len(str(quantized).split('.')[-1]) > decimal_places:
        raise ValidationError(f'El monto puede tener máximo {decimal_places} decimales')

    return amount