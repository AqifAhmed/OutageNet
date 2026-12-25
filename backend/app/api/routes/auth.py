from fastapi import APIRouter, Response

from app.api.deps import CurrentUser, Db, RedisClient
from app.schemas import auth as s
from app.services.auth import invitations, password_reset, sessions
from app.workers.tasks import send_account_email

router = APIRouter(prefix="/auth", tags=["Authentication and onboarding"])


def _session_out(user) -> s.SessionOut:
    tokens = sessions.start_session(user)
    return s.SessionOut(
        user=s.UserOut.model_validate(user), access_token=tokens.access_token, refresh_token=tokens.refresh_token
    )


@router.post("/invitations/redeem", status_code=201)
def redeem_invitation(body: s.RedeemIn, db: Db) -> s.SessionOut:
    user = invitations.redeem_invitation(db, body.token, body.full_name, body.password)
    db.commit()
    return _session_out(user)


@router.post("/login")
def login(body: s.LoginIn, db: Db) -> s.SessionOut:
    return _session_out(sessions.login(db, body.email, body.password))


@router.post("/refresh")
def refresh(body: s.RefreshIn, db: Db, redis: RedisClient) -> s.AccessTokenOut:
    return s.AccessTokenOut(access_token=sessions.refresh(db, redis, body.refresh_token))


@router.post("/logout", status_code=204)
def logout(body: s.RefreshIn, redis: RedisClient) -> Response:
    sessions.logout(redis, body.refresh_token)
    return Response(status_code=204)


@router.post("/password-reset", status_code=202)
def request_password_reset(body: s.PasswordResetIn, db: Db, redis: RedisClient) -> dict:
    found = password_reset.request_reset(db, redis, body.email)
    if found:
        user, token = found
        send_account_email.delay("password_reset", user.email, user.full_name, token)
    return {"message": "If the address has an account, a reset link is on its way"}


@router.post("/password-reset/confirm", status_code=204)
def confirm_password_reset(body: s.PasswordResetConfirmIn, db: Db, redis: RedisClient) -> Response:
    password_reset.confirm_reset(db, redis, body.token, body.new_password)
    db.commit()
    return Response(status_code=204)


@router.get("/me")
def me(user: CurrentUser) -> s.MeOut:
    return s.MeOut.model_validate(user)
