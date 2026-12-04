"""Clickedu browser integration for the Institut Cubelles student portal."""

import logging
from datetime import date, datetime
from urllib.parse import urljoin

from playwright.async_api import (
    async_playwright,
    TimeoutError as PlaywrightTimeoutError,
)

from attendance import Absence

logger = logging.getLogger("clickedu")


class ClickeduClient:
    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        headless: bool = True,
    ):
        self.url = url.rstrip("/")
        self.username = username
        self.password = password
        self.headless = headless

    async def fetch_absences(
        self,
        start: date,
        end: date,
    ) -> list[Absence]:
        """Return the signed-in user's absences in the inclusive date range."""

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=self.headless
            )

            try:
                page = await browser.new_page()

                # Open the school's login page.
                response = await page.goto(
                    self.url,
                    wait_until="domcontentloaded",
                )

                if response and response.status == 403:
                    raise RuntimeError(
                        "Clickedu ha risposto 403 all'URL iniziale "
                        f"{response.url} prima del login. "
                        "Apri lo stesso URL nel browser normale: se lì si apre, "
                        "ma Playwright riceve 403, il portale sta rifiutando "
                        "l'accesso automatizzato; serve verificare con la scuola "
                        "o con Clickedu se questo tipo di accesso è consentito."
                    )

                # The portal's cookie notice can cover the login form.
                cookie_button = page.locator("#buttonCookies")
                if await cookie_button.is_visible():
                    await cookie_button.click()

                username_input = page.locator("#frmLogin #username")
                password_input = page.locator("#frmLogin #password")
                try:
                    await username_input.wait_for(state="visible", timeout=15000)
                except PlaywrightTimeoutError:
                    raise RuntimeError(
                        "La pagina Clickedu non mostra il modulo di accesso. "
                        "Controlla l'URL configurato."
                    )

                await username_input.fill(self.username)
                await password_input.fill(self.password)
                try:
                    async with page.expect_navigation(
                        wait_until="domcontentloaded",
                        timeout=20000,
                    ) as navigation:
                        await page.locator(
                            '#frmLogin input[type="submit"]'
                        ).click()
                    login_response = await navigation.value
                except PlaywrightTimeoutError:
                    login_response = None

                if login_response and login_response.status == 403:
                    raise RuntimeError(
                        "Clickedu ha rifiutato il login (403 Forbidden)."
                    )

                if await username_input.is_visible():
                    raise RuntimeError(
                        "Il login Clickedu non è riuscito. Verifica username e "
                        "password nel file di configurazione."
                    )

                # Navigate to the attendance page.
                attendance_url = urljoin(
                    self.url + "/",
                    "students/fitxa_alumne.php?p=diaadia&ce_cl=36_238",
                )

                response = await page.goto(
                    attendance_url,
                    wait_until="domcontentloaded",
                )

                if response and response.status == 403:
                    logger.error(
                        "Clickedu ha restituito 403 sulla pagina delle presenze."
                    )
                    raise RuntimeError(
                        "Accesso alla pagina delle presenze rifiutato "
                        "(403 Forbidden). Verifica il login e le autorizzazioni."
                    )

                logger.info(
                    "URL dopo la navigazione: %s",
                    page.url,
                )
                logger.info(
                    "Titolo della pagina: %s",
                    await page.title(),
                )

                # The page initially shows only the selected evaluation.
                # Expand all evaluations so the requested date range can cross
                # an evaluation boundary without silently omitting records.
                espandi_tutti = page.locator("#veureamagar")
                try:
                    await espandi_tutti.wait_for(state="visible", timeout=20000)
                    await espandi_tutti.click()
                    tabella = page.locator("#continc_detalls table")
                    await tabella.wait_for(
                        state="attached",
                        timeout=20000,
                    )

                except PlaywrightTimeoutError:
                    logger.error(
                        "Tabella assenze non trovata. URL: %s",
                        page.url,
                    )

                    raise RuntimeError(
                        "Impossibile caricare i dettagli delle assenze di Clickedu. "
                        "Verifica il login e la disponibilità della scheda "
                        "'Día a día'."
                    )

                righe = page.locator("#continc_detalls table tbody tr")
                righe_count = await righe.count()
                assenze: list[Absence] = []

                for i in range(righe_count):
                    celle = righe.nth(i).locator("td")

                    if await celle.count() < 6:
                        continue

                    data_testo = (
                        await celle.nth(0).inner_text()
                    ).strip()

                    orario = (
                        await celle.nth(1).inner_text()
                    ).strip()

                    materia = (
                        await celle.nth(2).inner_text()
                    ).strip()

                    parametro = (
                        await celle.nth(3).inner_text()
                    ).strip()
                    stato = (
                        await celle.nth(4).inner_text()
                    ).strip()

                    if parametro.casefold() != "asistencia":
                        continue
                    if not any(
                        marker in stato.casefold()
                        for marker in ("ausencia", "absencia", "absència")
                    ):
                        continue

                    try:
                        giorno = datetime.strptime(
                            data_testo,
                            "%d/%m/%Y",
                        ).date()
                    except ValueError:
                        logger.warning(
                            "Data non riconosciuta nella tabella: %s",
                            data_testo,
                        )
                        continue

                    if not start <= giorno <= end:
                        continue

                    assenze.append(
                        Absence(
                            day=giorno,
                            description=materia,
                            hours=orario,
                            status=stato,
                        )
                    )

                logger.info(
                    "Trovate %d assenze nel periodo richiesto.",
                    len(assenze),
                )

                return assenze

            finally:
                await browser.close()
