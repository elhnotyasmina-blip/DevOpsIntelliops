"""Tests de la configuration sécurisée du canal Email."""

from dataclasses import FrozenInstanceError, replace
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.agents.notification.email_config import (
    DEFAULT_SENDER,
    MAILPIT_HOST,
    MAILPIT_PORT,
    EmailConfig,
    EmailConfigurationError,
    EmailEnvironment,
    resolve_email_environment,
    validate_email_address,
)

# ============================================================
# FIXTURES
# ============================================================


@pytest.fixture
def production_env():
    """Configuration fictive de production."""

    return {
        "APP_ENV": "production",
        "INTELLIOPS_ENV": "prod",
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": "587",
        "SMTP_FROM": "intelliops@example.com",
        "SMTP_USERNAME": "integration-user",
        "SMTP_PASSWORD": uuid4().hex,
    }


@pytest.fixture
def production_config(production_env):
    return EmailConfig.from_env(production_env)


@pytest.fixture
def dev_config():
    return EmailConfig.from_env({})


# ============================================================
# 1. RESOLUTION DES ENVIRONNEMENTS
# ============================================================


@pytest.mark.parametrize(
    "app_env",
    [
        "",
        "dev",
        "development",
        "local",
        "test",
        "DEV",
        " Dev ",
    ],
)
def test_resolve_development_environment(app_env):
    result = resolve_email_environment({
        "APP_ENV": app_env,
    })

    assert result == EmailEnvironment.DEV


def test_resolve_staging_environment():
    result = resolve_email_environment({
        "APP_ENV": "production",
        "INTELLIOPS_ENV": "staging",
    })

    assert result == EmailEnvironment.STAGING


@pytest.mark.parametrize(
    "deployment",
    ["prod", "production", "PROD", " Prod "],
)
def test_resolve_production_environment(deployment):
    result = resolve_email_environment({
        "APP_ENV": "production",
        "INTELLIOPS_ENV": deployment,
    })

    assert result == EmailEnvironment.PRODUCTION


@pytest.mark.parametrize(
    "deployment",
    ["dev", "development", "local", "test"],
)
def test_resolve_explicit_dev_environment(deployment):
    assert resolve_email_environment({
        "INTELLIOPS_ENV": deployment,
    }) == EmailEnvironment.DEV


@pytest.mark.parametrize(
    "deployment",
    ["unknown", "preprod", "invalid"],
)
def test_reject_unknown_deployment(deployment):
    with pytest.raises(EmailConfigurationError):
        resolve_email_environment({
            "INTELLIOPS_ENV": deployment,
        })


@pytest.mark.parametrize(
    "app_env",
    ["production", "prod", "staging", "unknown"],
)
def test_reject_ambiguous_environment_without_deployment(app_env):
    with pytest.raises(
        EmailConfigurationError,
        match="INTELLIOPS_ENV",
    ):
        resolve_email_environment({
            "APP_ENV": app_env,
        })


@pytest.mark.parametrize(
    ("app_env", "deployment"),
    [
        ("production", "dev"),
        ("dev", "prod"),
        ("local", "production"),
        ("test", "prod"),
        ("staging", "prod"),
        ("unknown", "production"),
    ],
)
def test_reject_conflicting_environments(
    app_env,
    deployment,
):
    with pytest.raises(EmailConfigurationError):
        resolve_email_environment({
            "APP_ENV": app_env,
            "INTELLIOPS_ENV": deployment,
        })


# ============================================================
# 2. DEVELOPPEMENT
# ============================================================


def test_development_defaults(dev_config):
    assert dev_config.environment == (
        EmailEnvironment.DEV
    )

    assert dev_config.host == MAILPIT_HOST

    assert dev_config.port == MAILPIT_PORT

    assert dev_config.sender == DEFAULT_SENDER

    assert dev_config.username is None
    assert dev_config.password is None

    assert dev_config.use_tls is False
    assert dev_config.start_tls is False

    assert dev_config.timeout_seconds == 10.0


@pytest.mark.parametrize(
    "host",
    ["mailpit", "MAILPIT", "localhost", "127.0.0.1"],
)
def test_development_accepts_local_smtp(host):
    config = EmailConfig.from_env({
        "APP_ENV": "dev",
        "SMTP_HOST": host,
    })

    assert config.host == host.lower()


def test_development_accepts_custom_local_port():
    config = EmailConfig.from_env({
        "APP_ENV": "dev",
        "SMTP_HOST": "127.0.0.1",
        "SMTP_PORT": "11025",
    })

    assert config.port == 11025

    assert config.use_tls is False
    assert config.start_tls is False


@pytest.mark.parametrize(
    "host",
    [
        "smtp.example.com",
        "smtp.gmail.com",
        "smtp.office365.com",
        "192.0.2.10",
    ],
)
def test_development_rejects_external_smtp(host):
    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env({
            "APP_ENV": "dev",
            "SMTP_HOST": host,
            "SMTP_PORT": "587",
        })


def test_development_ignores_credentials(production_env):
    env = {
        **production_env,
        "APP_ENV": "dev",
        "INTELLIOPS_ENV": "dev",
        "SMTP_HOST": "mailpit",
        "SMTP_PORT": "1025",
    }

    config = EmailConfig.from_env(env)

    assert config.username is None

    assert config.password is None


def test_development_rejects_wrong_mailpit_port():
    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env({
            "APP_ENV": "dev",
            "SMTP_HOST": "mailpit",
            "SMTP_PORT": "587",
        })


def test_development_accepts_custom_sender():
    config = EmailConfig.from_env({
        "APP_ENV": "dev",
        "SMTP_FROM": "agent@example.local",
    })

    assert config.sender == "agent@example.local"


# ============================================================
# 3. STAGING
# ============================================================


def test_staging_uses_mailpit():
    config = EmailConfig.from_env({
        "APP_ENV": "production",
        "INTELLIOPS_ENV": "staging",
    })

    assert config.environment == (
        EmailEnvironment.STAGING
    )

    assert config.host == MAILPIT_HOST

    assert config.port == MAILPIT_PORT

    assert config.sender == DEFAULT_SENDER

    assert config.username is None
    assert config.password is None

    assert config.use_tls is False
    assert config.start_tls is False


def test_staging_ignores_production_configuration(
    production_env,
):
    env = {
        **production_env,
        "INTELLIOPS_ENV": "staging",
    }

    config = EmailConfig.from_env(env)

    assert config.environment == (
        EmailEnvironment.STAGING
    )

    assert config.host == "mailpit"

    assert config.port == 1025

    assert config.username is None

    assert config.password is None

    assert config.use_tls is False

    assert config.start_tls is False


def test_staging_ignores_invalid_smtp_port():
    config = EmailConfig.from_env({
        "APP_ENV": "production",
        "INTELLIOPS_ENV": "staging",
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": "invalid",
    })

    assert config.host == "mailpit"

    assert config.port == 1025


def test_staging_preserves_configured_sender():
    config = EmailConfig.from_env({
        "APP_ENV": "production",
        "INTELLIOPS_ENV": "staging",
        "SMTP_FROM": "staging@example.local",
    })

    assert config.sender == "staging@example.local"


def test_staging_rejects_direct_external_configuration(
    dev_config,
):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            environment=EmailEnvironment.STAGING,
            host="smtp.example.com",
            port=587,
        )


def test_staging_rejects_direct_wrong_port(dev_config):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            environment=EmailEnvironment.STAGING,
            port=465,
        )


# ============================================================
# 4. PRODUCTION ET TLS
# ============================================================


def test_production_starttls_configuration(production_config):
    assert production_config.environment == (
        EmailEnvironment.PRODUCTION
    )

    assert production_config.host == (
        "smtp.example.com"
    )

    assert production_config.port == 587

    assert production_config.sender == (
        "intelliops@example.com"
    )

    assert production_config.username == (
        "integration-user"
    )

    assert production_config.password is not None

    assert production_config.use_tls is False

    assert production_config.start_tls is True


def test_production_implicit_tls_configuration(production_env):
    production_env["SMTP_PORT"] = "465"

    config = EmailConfig.from_env(
        production_env,
    )

    assert config.port == 465

    assert config.use_tls is True

    assert config.start_tls is False


def test_production_defaults_to_port_587(production_env):
    production_env.pop("SMTP_PORT")

    config = EmailConfig.from_env(
        production_env,
    )

    assert config.port == 587

    assert config.start_tls is True


def test_production_does_not_allow_disabling_tls(
    production_env,
):
    production_env["MAIL_REQUIRE_TLS"] = "false"

    config = EmailConfig.from_env(
        production_env,
    )

    assert config.start_tls is True


@pytest.mark.parametrize(
    "port",
    ["25", "1025", "2525", "80", "443"],
)
def test_production_rejects_non_tls_ports(
    production_env,
    port,
):
    production_env["SMTP_PORT"] = port

    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env(production_env)


@pytest.mark.parametrize(
    "host",
    ["mailpit", "localhost", "127.0.0.1"],
)
def test_production_rejects_local_smtp(
    production_env,
    host,
):
    production_env["SMTP_HOST"] = host

    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env(production_env)


# ============================================================
# 5. PARAMETRES OBLIGATOIRES EN PRODUCTION
# ============================================================


@pytest.mark.parametrize(
    "variable",
    [
        "SMTP_HOST",
        "SMTP_FROM",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
    ],
)
def test_production_rejects_missing_required_parameter(
    production_env,
    variable,
):
    production_env.pop(variable)

    with pytest.raises(
        EmailConfigurationError,
        match=variable,
    ):
        EmailConfig.from_env(production_env)


@pytest.mark.parametrize(
    "variable",
    [
        "SMTP_HOST",
        "SMTP_FROM",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
    ],
)
def test_production_rejects_blank_required_parameter(
    production_env,
    variable,
):
    production_env[variable] = "   "

    with pytest.raises(
        EmailConfigurationError,
        match=variable,
    ):
        EmailConfig.from_env(production_env)


# ============================================================
# 6. VALIDATION DES PORTS
# ============================================================


@pytest.mark.parametrize(
    "port",
    ["", "invalid", "587.5", "0", "-1", "65536"],
)
def test_reject_invalid_environment_port(
    production_env,
    port,
):
    production_env["SMTP_PORT"] = port

    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env(production_env)


@pytest.mark.parametrize(
    "port",
    [0, -1, 65536, True, False, 587.5, "587"],
)
def test_reject_invalid_direct_port(
    dev_config,
    port,
):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            port=port,
        )


# ============================================================
# 7. VALIDATION DES SERVEURS SMTP
# ============================================================


@pytest.mark.parametrize(
    "host",
    [
        "",
        "smtp example.com",
        "https://smtp.example.com",
        "smtp.example.com:587",
        "user@smtp.example.com",
        "smtp.example.com/path",
        "smtp.example.com\n",
        None,
    ],
)
def test_reject_invalid_host(dev_config, host):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            host=host,
        )


# ============================================================
# 8. VALIDATION DES ADRESSES EMAIL
# ============================================================


@pytest.mark.parametrize(
    "address",
    [
        "admin@example.local",
        "support@example.com",
        "agent+alert@example.org",
        "first.last@example.com",
    ],
)
def test_validate_valid_email_addresses(address):
    assert validate_email_address(address) == address


@pytest.mark.parametrize(
    "address",
    [
        "",
        " ",
        "invalid-address",
        "@example.com",
        "admin@",
        "admin@example.com,other@example.com",
        "Admin <admin@example.com>",
        "admin@example.com\r\nBcc:other@example.com",
        "admin@example.com\n",
        "admin@example.com\x00",
        "user name@example.com",
        "admin@\u00e9xample.com",
        None,
        123,
    ],
)
def test_reject_invalid_email_addresses(address):
    with pytest.raises(EmailConfigurationError):
        validate_email_address(address)


def test_reject_invalid_sender_in_configuration():
    with pytest.raises(EmailConfigurationError):
        EmailConfig.from_env({
            "APP_ENV": "dev",
            "SMTP_FROM": "invalid-sender",
        })


def test_address_validation_does_not_expose_input():
    invalid_address = (
        "confidential-address"
    )

    with pytest.raises(
        EmailConfigurationError,
    ) as error:
        validate_email_address(invalid_address)

    assert invalid_address not in str(error.value)


# ============================================================
# 9. VALIDATION DES TIMEOUTS
# ============================================================


@pytest.mark.parametrize(
    "timeout",
    [
        0,
        -1,
        121,
        True,
        False,
        "10",
        None,
        float("nan"),
        float("inf"),
    ],
)
def test_reject_invalid_timeout(
    dev_config,
    timeout,
):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            timeout_seconds=timeout,
        )


@pytest.mark.parametrize(
    "timeout",
    [0.5, 5, 30, 120],
)
def test_accept_valid_timeout(
    dev_config,
    timeout,
):
    config = replace(
        dev_config,
        timeout_seconds=timeout,
    )

    assert config.timeout_seconds == timeout


# ============================================================
# 10. PROTECTION DES IDENTIFIANTS
# ============================================================


def test_production_password_is_protected(
    production_env,
):
    config = EmailConfig.from_env(
        production_env,
    )

    assert isinstance(
        config.password,
        SecretStr,
    )

    assert (
        config.password.get_secret_value()
        == production_env["SMTP_PASSWORD"]
    )

    assert production_env["SMTP_PASSWORD"] not in (
        repr(config)
    )

    assert production_env["SMTP_USERNAME"] not in (
        repr(config)
    )


def test_production_error_does_not_expose_password(
    production_env,
):
    production_env["SMTP_PORT"] = "invalid"

    with pytest.raises(
        EmailConfigurationError,
    ) as error:
        EmailConfig.from_env(production_env)

    assert production_env["SMTP_PASSWORD"] not in (
        str(error.value)
    )


@pytest.mark.parametrize(
    "environment",
    [
        EmailEnvironment.DEV,
        EmailEnvironment.STAGING,
    ],
)
def test_nonproduction_rejects_direct_credentials(
    dev_config,
    environment,
):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            environment=environment,
            username="integration-user",
            password=SecretStr(uuid4().hex),
        )


def test_production_rejects_unprotected_password(
    production_config,
):
    with pytest.raises(EmailConfigurationError):
        replace(
            production_config,
            password=uuid4().hex,
        )


# ============================================================
# 11. IMMUTABILITE ET VALIDATION DIRECTE
# ============================================================


def test_configuration_is_immutable(dev_config):
    with pytest.raises(FrozenInstanceError):
        dev_config.port = 465


def test_reject_invalid_environment_type(dev_config):
    with pytest.raises(EmailConfigurationError):
        replace(
            dev_config,
            environment="production",
        )


# ============================================================
# 12. LECTURE DES VARIABLES SYSTEME
# ============================================================


def test_from_env_reads_process_environment(
    monkeypatch,
):
    variables = [
        "APP_ENV",
        "INTELLIOPS_ENV",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_FROM",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
    ]

    for variable in variables:
        monkeypatch.delenv(
            variable,
            raising=False,
        )

    monkeypatch.setenv(
        "APP_ENV",
        "dev",
    )

    monkeypatch.setenv(
        "SMTP_HOST",
        "127.0.0.1",
    )

    monkeypatch.setenv(
        "SMTP_PORT",
        "1025",
    )

    monkeypatch.setenv(
        "SMTP_FROM",
        "agent@example.local",
    )

    config = EmailConfig.from_env()

    assert config.environment == (
        EmailEnvironment.DEV
    )

    assert config.host == "127.0.0.1"

    assert config.port == 1025

    assert config.sender == (
        "agent@example.local"
    )