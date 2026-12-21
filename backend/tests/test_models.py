# backend/tests/test_models.py
from datetime import date
from decimal import Decimal
from app.models import BankMovement, Echeq


def test_create_movement_and_echeq(db_session):
    mv = BankMovement(
        external_ref="MOV-001",
        movement_date=date(2026, 12, 15),
        cuit="30711223344",
        description="TRANSF 30711223344 FAC-A-0001",
        amount_ars=Decimal("1500000.00"),
        payment_type="transfer",
    )
    db_session.add(mv)
    db_session.commit()
    db_session.refresh(mv)

    eq = Echeq(
        echeq_number="ECHQ-998811",
        issuer_cuit="30711223344",
        issuer_name="Electro Sur S.R.L.",
        amount_ars=Decimal("500000.00"),
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 24),
        status="en_cartera",
        bank_movement_id=mv.id,
    )
    db_session.add(eq)
    db_session.commit()

    assert mv.id is not None
    assert eq.bank_movement.external_ref == "MOV-001"
