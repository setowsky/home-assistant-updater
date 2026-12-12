"use strict";

const $ = id => document.getElementById(id);
const tabs = {
  overview:["Dashboard","Przegląd"], updates:["Updates","Aktualizacje"],
  history:["History","Historia"], backups:["Backups","Kopie zapasowe"],
  settings:["Settings","Ustawienia"], logs:["Logs","Logi"]
};
const labels = {
  core:["Core","Core"], os:["Operating System","System operacyjny"],
  supervisor:["Supervisor","Supervisor"], addons:["Apps","Aplikacje"],
  community:["Community software","Oprogramowanie społeczności"], self:["Updater","Updater"],
  firmware:["Device firmware","Firmware urządzeń"], unknown:["Other","Inne"],
  automatic:["Automatic","Automatyczny"], safe:["Safe","Bezpieczny"], notify:["Notify only","Tylko powiadomienia"],
  dry:["Dry Run","Symulacja"], manual:["Manual","Ręczny"],
  manual_required:["Manual update required","Wymagana aktualizacja ręczna"],
  native_supervisor:["Native Supervisor updates","Natywne aktualizacje Supervisora"],
  waiting:["Release delay","Opóźnienie wydania"], skipped:["Version skipped","Wersja pominięta"],
  excluded:["Excluded","Wykluczono"], withdrawn:["Release withdrawn","Wydanie wycofane"],
  unavailable:["Unavailable","Niedostępna"], prerelease:["Pre-release","Wersja testowa"],
  stability_unknown:["Stability unknown","Nieustalony typ wydania"],
  compatibility_unknown:["Compatibility unknown","Zgodność nieustalona"],
  breaking:["Review release notes","Sprawdź informacje o wydaniu"],
  notes_reviewed:["Notes reviewed","Sprawdzono informacje o wydaniu"],
  requires_core:["Requires newer Core","Wymaga nowszego Core"],
  restart_disabled:["Restarts disabled","Restarty wyłączone"],
  firmware_disabled:["Firmware excluded","Firmware wykluczone"],
  verified:["Verified","Zweryfikowana"], external:["External","Zewnętrzna"],
  expired:["Expired","Usunięta przez retencję"], missing:["Missing","Niedostępna"],
  full:["Full","Pełna"], partial:["Partial","Częściowa"],
  starting:["Preparing","Przygotowanie"], installing:["Updating","Aktualizowanie"],
  done:["Completed","Zakończono"], failed:["Failed","Błąd"], updated:["Installed","Zainstalowano"],
  already_installed:["Already installed","Już zainstalowana"], deferred:["Deferred","Odłożono"],
  error:["Error","Błąd"], warning:["Warning","Ostrzeżenie"], info:["Information","Informacja"],
  queue_busy:["A maintenance session is already active","Sesja serwisowa już trwa"],
  invalid_settings:["Check settings and try again","Sprawdź ustawienia i spróbuj ponownie"]
};
let data, active = "overview", options = {}, requestFailed = false;
let search = "", category = "", sorting = "name", logLevel = "", toastTimer;
let statusRequest = 0;
const pl = () => data?.settings.language === "pl";
const lang = (en, polish) => pl() ? polish : en;
const t = key => data?.messages[key] || labels[key]?.[Number(pl())] || key;
const date = value => value ? new Intl.DateTimeFormat(pl() ? "pl-PL" : "en-GB", {
  dateStyle:"medium", timeStyle:"short", timeZone:data?.system.timezone || "UTC"
}).format(new Date(value)) : "—";

function node(tag, value, cls) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (cls) element.className = cls;
  return element;
}

function el(tag, cls, ...children) {
  const element = node(tag, undefined, cls);
  element.append(...children);
  return element;
}

function button(label, fn, primary=false) {
  const result = node("button", label, primary ? "button primary" : "button");
  result.type = "button";
  if (fn) result.addEventListener("click", fn);
  return result;
}

function link(label, href, cls) {
  const result = node("a", label, cls);
  result.href = href;
  if (/^https?:/i.test(href)) {
    result.target = "_blank";
    result.rel = "noopener noreferrer";
  }
  return result;
}

function select(values, current) {
  const picker = node("select");
  for (const [value, label] of values) {
    const option = node("option", label);
    option.value = value;
    picker.append(option);
  }
  picker.value = current ?? "";
  return picker;
}

function fields(rows) {
  return el("dl", "", ...rows.map(([key, value]) => el("div", "", node("dt",key), node("dd",value))));
}

function card(title, ...children) {
  return el("section", "panel", node("h2", title), ...children);
}

function bytes(value) {
  if (typeof value !== "number") return "—";
  return new Intl.NumberFormat(pl() ? "pl" : "en", {maximumFractionDigits:2}).format(value / 2**30) + " GiB";
}

function show(message, error=false) {
  const box = $("toast");
  window.clearTimeout(toastTimer);
  box.hidden = false;
  box.classList.toggle("error", error);
  box.textContent = message;
  toastTimer = window.setTimeout(() => { box.hidden = true; }, 6500);
}

async function api(path, method="GET", body) {
  const response = await fetch("./api/" + path, {
    method,
    headers:{"Content-Type":"application/json","X-Updater-Request":"1"},
    body:body === undefined ? undefined : JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "api_rejected");
  return result;
}

async function command(name, component) {
  try {
    await api("action/" + name, "POST", {component});
    const message = {apply:"manual_run_accepted", cancel_queued:"manual_cancelled"}[name] || "request_queued";
    show(t(message));
    await loadStatus();
  } catch (error) { show(t(error.message), true); }
}

async function preview() {
  try {
    const result = await api("preview", "POST", {});
    const names = Object.fromEntries(data.items.map(item => [item.key, item.name]));
    const lines = [...result.checks.map(t), ...result.queue.map(i => i.name + " · " + i.target),
      ...Object.entries(result.blocked).map(([key, reason]) => (names[key] || key) + " · " + t(reason))];
    $("dialog-content").replaceChildren(
      node("h2",lang("Dry Run","Symulacja")),
      node("p",lang("Read-only assessment. The configuration and backup are checked during a live session.",
        "Ocena tylko do odczytu. Właściwa sesja sprawdzi konfigurację i kopię zapasową."),"help"),
      el("ul","",...lines.map(line => node("li",line))),
      node("p",lines.length ? "" : t("nothing_to_update"),"help"),
      fields([[lang("Next maintenance window","Następne okno serwisowe"),date(result.next)]])
    );
    $("dialog").showModal();
  } catch (error) { show(t(error.message), true); }
}

function overview() {
  const title = el("div", "", node("h2"), node("p"));
  title.id = "overview-title";
  title.setAttribute("aria-live","polite");
  const pause = button("",() => command(data.paused ? "resume" : "pause"));
  pause.id = "overview-pause";
  const apply = button(lang("Update all","Aktualizuj wszystko"),() => command("apply"));
  apply.id = "overview-apply";
  const cancel = button("",() => command("cancel_queued"));
  cancel.id = "overview-cancel";
  const actions = el("div","actions",
    button(lang("Check updates","Sprawdź aktualizacje"),() => command("scan"),true),
    apply, cancel, pause, button(lang("Create backup","Utwórz kopię"),() => command("backup")),
    button(lang("Dry Run","Symuluj aktualizacje"),preview)
  );
  const body = node("div");
  body.id = "overview-body";
  const view = el("div","",el("section","hero",title,actions),body);
  paintOverview(view);
  return view;
}

function paintOverview(root) {
  const {system, activity} = data;
  const count = data.items.filter(i => i.available).length;
  const current = activity.active ? activity.queue[activity.position] : null;
  const own = data.items.find(item => item.category === "self");
  const title = root.querySelector("#overview-title");
  const body = root.querySelector("#overview-body");
  if (!title || !body) return;
  const next = activity.resume_at || data.next;
  const consentBlocked = Object.values(data.blocked).includes("marketplace_consent_required");
  const stamp = JSON.stringify([activity, data.message, data.paused, data.checked, data.next, data.last_session,
    data.last_backup, data.updated, data.settings.mode, system, count, own, consentBlocked]);
  if (body.dataset.status === stamp) return;
  body.dataset.status = stamp;
  const working = activity.stage !== "idle";
  const task = working ? t(activity.stage) : lang("No active task","Brak aktywnego zadania");
  const heading = working ? task : !data.checked ? lang("Waiting for first check","Oczekiwanie na pierwsze sprawdzenie")
    : count ? lang("Updates available","Dostępne aktualizacje") : lang("System up to date","System jest aktualny");
  const headline = title.querySelector("h2");
  if (headline.textContent !== heading) headline.textContent = heading;
  const subhead = title.querySelector("p");
  const timing = activity.window_end && !activity.resume_at
    ? lang("Current window ends","Koniec bieżącego okna") + " · " + date(activity.window_end)
    : activity.manual ? lang("Manual update","Aktualizacja ręczna")
    : next
      ? (activity.resume_at ? lang("Next window","Najbliższe okno") : lang("Next automatic session","Następna sesja automatyczna")) + " · " + date(next)
      : task;
  if (subhead.textContent !== timing) subhead.textContent = timing;
  root.querySelector("#overview-pause").textContent = data.paused ? lang("Resume","Wznów") : lang("Pause","Wstrzymaj");
  root.querySelector("#overview-apply").disabled = !!activity.queued_request?.run_now || activity.active || data.paused
    || ["notify","dry"].includes(data.settings.mode);
  const cancel = root.querySelector("#overview-cancel");
  cancel.hidden = !activity.queued_request;
  cancel.textContent = activity.manual ? lang("Cancel manual request","Anuluj ręczne zlecenie")
    : lang("Cancel queued update","Anuluj oczekujące zlecenie");

  const metric = (label,value) => el("div","metric",node("span",label),node("strong",value));
  const live = el("section","live-detail");
  if (activity.queued_request && !activity.active) {
    live.append(node("p",lang("Requested","Zlecono") + " · " + date(activity.queued_request.requested_at)));
    if (activity.stage === "window_queued") {
      live.append(node("p",lang("This request will start when the window opens. Choose Update all to start the checks now.",
        "To zlecenie ruszy po otwarciu okna. Wybierz Aktualizuj wszystko, aby rozpocząć sprawdzanie teraz.")));
    } else if (activity.stage === "checking_configuration") {
      live.append(node("p",lang("Supervisor is checking the configuration. Installation begins after the full backup is verified.",
        "Supervisor sprawdza konfigurację. Instalacja zacznie się po zweryfikowaniu pełnej kopii.")));
    }
  } else if (activity.stage === "window_start") {
    live.append(node("p",lang("No installation is running. The plan below is checked again when the window opens.",
      "Żadna instalacja nie trwa. Updater sprawdzi plan ponownie po otwarciu okna.")));
  } else if (!current) {
    live.append(node("p",task));
  }
  if (current) live.append(node("p",current.name + (current.target ? " · " + current.target : "")));
  if (activity.started) live.append(node("p",lang("Started","Rozpoczęto") + " · " + date(activity.started)));
  if (activity.active && activity.queue.length) {
    live.append(node("p",lang("Processed","Przetworzone") + " · " + activity.position + " / " + activity.queue.length));
  }
  if (["creating_backup","installing"].includes(activity.stage)) {
    const pm = node("progress");
    const percent = activity.progress;
    pm.max = 100;
    if (typeof percent === "number") {
      pm.value = percent;
      live.append(node("p",lang("Reported by Supervisor","Postęp z Supervisora") + " · " + Math.round(percent) + "%"));
    } else {
      live.append(node("p",lang("Progress percentage unavailable","Brak procentowej informacji o postępie")));
    }
    pm.setAttribute("aria-label",lang("Current operation progress","Postęp bieżącej operacji"));
    live.append(pm);
  }
  const systemCard = card(lang("System","System"),fields([
    [t("core"),system.versions?.core || "—"],[t("os"),system.versions?.os || "—"],
    [t("supervisor"),system.versions?.supervisor || "—"],[t("self"),own?.installed || "—"],
    [lang("Time zone","Strefa czasowa"),system.timezone || "—"]
  ]));
  if (own?.available) {
    const found = node("p",lang("Updater update available","Dostępna aktualizacja Updatera") + " · " + own.target,"help");
    if (own.link) found.append(" · ",link(lang("Release notes","Informacje o wydaniu"),own.link));
    systemCard.append(found);
  }
  const queue = activity.queue.map((item, index) => {
    const status = !activity.active ? lang("Planned","Zaplanowano")
      : index < activity.position ? lang("Processed","Przetworzono")
      : index > activity.position ? lang("Waiting","Oczekuje")
      : activity.stage === "installing" ? lang("Installing","Instalowanie")
      : activity.stage === "verifying_update" ? lang("Verifying","Weryfikacja")
      : lang("Next in queue","Następny w kolejce");
    const row = el("li", "queue-row", node("strong",item.name), node("span",item.target || "—"),
      node("span",status));
    if (activity.active && index === activity.position) row.setAttribute("aria-current","step");
    return row;
  });
  const activityCard = card(lang("Maintenance activity","Aktywność serwisowa"),live,fields([
    [lang("Last check","Ostatnie sprawdzenie"),date(data.checked)],
    [lang("Last session","Ostatnia sesja"),date(data.last_session)],
    [lang("Last verified backup","Ostatnia zweryfikowana kopia"),date(data.last_backup?.date)],
    ...(activity.manual && data.next ? [[lang("Next automatic session","Następna sesja automatyczna"),date(data.next)]] : []),
    [lang("Mode","Tryb"),t(data.settings.mode)]
  ]));
  if (!activity.active && !activity.queued_request && activity.manual_result) {
    const result = activity.manual_result;
    activityCard.append(fields([[lang("Last manual request","Ostatnie ręczne zlecenie"),
      t(result.code) + " · " + date(result.date)]]));
  }
  body.replaceChildren(
    ...(consentBlocked ? [node("p",t("marketplace_consent_required"),"notice")] : []),
    ...(data.message && !(data.message === "outside_window" && activity.stage.startsWith("window_")) ? [node("p",t(data.message),"notice")] : []),
    el("section","metrics",
      metric(lang("Available updates","Dostępne aktualizacje"),count),
      metric(lang("Updated components","Zaktualizowane komponenty"),data.updated),
      metric(lang("Free space","Wolne miejsce"), typeof system.disk_free === "number" ? system.disk_free + " GiB" : "—"),
      metric(lang("Last backup","Ostatnia kopia"),data.last_backup ? t(data.last_backup.status) : "—")),
    el("div","columns",activityCard,systemCard),
    ...(queue.length ? [el("section","panel queue-panel",
      node("h2",activity.active ? lang("Update queue","Kolejka aktualizacji") : activity.manual
        ? lang("Manual update plan","Plan aktualizacji ręcznej") : lang("Next window plan","Plan na najbliższe okno")),
      el("ol","queue-list",...queue))] : [])
  );
}

function isEnabled(item) {
  const {settings} = data;
  return (settings.categories[item.category] ?? !["unknown","firmware"].includes(item.category))
    && (settings.components[item.key] ?? true);
}

function updates() {
  const filter = node("input");
  filter.type = "search";
  filter.value = search;
  filter.placeholder = lang("Search components","Szukaj komponentów");
  filter.setAttribute("aria-label",filter.placeholder);
  const categories = [...new Set(data.items.map(i => i.category))];
  const picker = select([["",lang("All categories","Wszystkie kategorie")], ...categories.map(key => [key,t(key)])],category);
  picker.setAttribute("aria-label",lang("Category","Kategoria"));
  const sorter = select([["name",lang("By name","Według nazwy")],["date",lang("Newest first","Od najnowszych")]],sorting);
  sorter.setAttribute("aria-label",lang("Sort","Sortowanie"));
  const list = node("section",undefined,"rows");
  function paint() {
    const items = data.items.filter(i => (i.available || !i.installable || data.settings.components[i.key] === false)
        && (!category || category === i.category) && i.name.toLowerCase().includes(search.toLowerCase()))
      .sort((a,b) => sorting === "name" ? a.name.localeCompare(b.name) :
        String(b.published || b.first_seen || "").localeCompare(String(a.published || a.first_seen || "")));
    list.replaceChildren(...items.map(item => {
      const auto = isEnabled(item);
      const own = data.settings.components[item.key] !== false;
      const skipped = data.settings.skipped[item.key] === item.target;
      const status = data.blocked[item.key] || (!item.installable ? "manual_required" : item.compatibility);
      const install = button(lang("Install","Zainstaluj"),() => command("apply",item.key));
      install.disabled = !item.available || !item.installable || item.native || skipped
        || item.marketplace_consent_required || data.activity.active || !!data.activity.queued_request
        || data.paused || ["notify","dry"].includes(data.settings.mode);
      const actions = el("div","right",install);
      if (item.available && item.target) {
        actions.append(button(skipped ? lang("Unskip","Cofnij pominięcie") : lang("Skip version","Pomiń wersję"),
          () => preference(item.key, skipped ? {unskip:true} : {skip:item.target})));
      }
      actions.append(button(own ? lang("Exclude","Wyłącz automatycznie") : lang("Include","Włącz automatycznie"),
        () => preference(item.key,{enabled:!own})));
      const sourceDate = item.published ? lang("Released","Wydano") : lang("First seen","Pierwsze wykrycie");
      const source = el("div","",node("strong",item.name),node("span",t(item.category) + (item.source ? " · " + item.source : "")),
        node("span",(item.installed || "—") + " → " + (item.target || "—")));
      const details = el("div","",node("strong",status === "unknown" ? t("compatibility_unknown") : t(status)),
        node("span",sourceDate + " · " + date(item.published || item.first_seen)),
        node("span",(auto ? lang("Automatic enabled","Automatyczne włączone") : lang("Automatic disabled","Automatyczne wyłączone")) +
          (item.restart ? " · " + lang("Restart required","Wymagany restart") : "")));
      if (item.link) details.append(link(lang("Release notes","Informacje o wydaniu"),item.link));
      return el("article","entry",source,details,actions);
    }));
    if (!items.length) list.append(node("p",lang("No matching updates","Brak pasujących aktualizacji"),"empty"));
  }
  filter.addEventListener("input",() => { search=filter.value; paint(); });
  picker.addEventListener("change",() => { category=picker.value; paint(); });
  sorter.addEventListener("change",() => { sorting=sorter.value; paint(); });
  paint();
  return el("div","",el("div","toolbar",filter,picker,sorter),list);
}

async function preference(component, change) {
  try {
    await api("preference","PUT",{component,...change});
    await loadStatus(true);
  } catch (error) { show(t(error.message),true); }
}

function numberControl(value,min,max,step=1) {
  const input=node("input");
  input.type="number"; input.value=value; input.min=min; input.max=max; input.step=step; input.required=true;
  return input;
}
function field(label,input) { input.setAttribute("aria-label",label); return el("label","",node("span",label),input); }
function check(label,on,callback) {
  const input=node("input"); input.type="checkbox"; input.checked=Boolean(on);
  input.addEventListener("change",() => callback(input.checked));
  return el("label","check",input,document.createTextNode(label));
}

function settingsView() {
  const config=structuredClone(data.settings);
  const controls=[];
  const bind=(key,label,input) => { controls.push([key,input]); return field(label,input); };
  const n=(key,label,min,max,step=1) => bind(key,label,numberControl(config[key],min,max,step));
  const choice=(key,label,values) => bind(key,label,select(values,config[key]));
  const time=node("input"); time.type="time"; time.value=config.start; time.required=true;
  const form=node("form",undefined,"settings");
  const section=(title,...children) => card(title,...children);
  const flags=Object.keys(labels).filter(key => ["core","os","supervisor","addons","community","self","firmware"].includes(key));
  const categories=flags.map(key => check(t(key),config.categories[key] ?? key !== "firmware",checked => {
    config.categories[key]=checked;
  }));
  const days=(pl()?["Pn","Wt","Śr","Cz","Pt","So","Nd"]:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]);
  const locales=[["en","English"],["pl","Polski"]];
  const theme=[["auto",lang("System","Systemowy")],["light",lang("Light","Jasny")],["dark",lang("Dark","Ciemny")]];
  const mode=["automatic","safe","notify","dry","manual"].map(key=>[key,t(key)]);
  const locations=[...new Set([...(options.locations || []),config.backup_location].filter(Boolean))];
  const recipients=[...new Set(["persistent_notification.create",...(options.notifications || []),...config.notifications])];
  form.append(
    section(lang("Schedule","Harmonogram"),
      node("p",lang("The start time, days and window apply to automatic updates. Manually started updates can run at any time, including required restarts.",
        "Godzina, dni i okno dotyczą aktualizacji automatycznych. Aktualizacje ręczne mogą działać o dowolnej porze, także gdy wymagają restartu."),"help"),
      el("div","fields",
      choice("mode",lang("Mode","Tryb"),mode),bind("start",lang("Start time","Godzina rozpoczęcia"),time),
      n("window_minutes",lang("Automatic window in minutes","Długość okna automatycznego w minutach"),15,720),
      n("check_minutes",lang("Check interval in minutes","Sprawdzaj co tyle minut"),10,1440),
      n("delay_days",lang("Release delay in days","Opóźnienie wydania w dniach"),0,90),
      n("core_month_delay",lang("Monthly Core delay in days","Opóźnienie nowych wydań Core w dniach"),0,90),
      n("retries",lang("Retry attempts","Ponowienia"),0,5)),
      el("div","days",...days.map((day,index)=>check(day,config.weekdays.includes(index),checked=>{
        config.weekdays=checked?[...config.weekdays,index]:config.weekdays.filter(i=>i!==index);
      })))),
    section(lang("Backups and safety","Kopie i zabezpieczenia"),el("div","fields",
      n("minimum_gib",lang("Minimum free space (GiB)","Minimalne wolne miejsce (GiB)"),1,10000,0.1),
      n("retention",lang("Number of backups to retain","Liczba przechowywanych kopii"),1,100),
      choice("backup_location",lang("Backup location","Lokalizacja kopii"),[
        ["",lang("Local","Lokalna")],...locations.map(x=>[x,x])
      ])),
      ...[
        ["extra_critical_backups",lang("Extra backups for critical updates","Dodatkowe kopie przed krytycznymi aktualizacjami")],
        ["restart",lang("Allow required restarts","Zezwól na wymagane restarty")],
        ["block_breaking",lang("Block flagged release notes","Blokuj potencjalnie niekompatybilne wydania")],
        ["prereleases",lang("Allow pre-release software","Zezwól na wydania testowe")]
      ].map(([key,label])=>check(label,config[key],checked=>{config[key]=checked;}))),
    section(lang("Automatic updates","Automatyczne aktualizacje"),...categories,
      node("p",lang("The Supervisor’s native auto-update follows its own settings.",
        "Natywny mechanizm Supervisora korzysta z własnych ustawień."),"help")),
    section(lang("Appearance and notifications","Wygląd i powiadomienia"),el("div","fields",
      choice("language",lang("Language","Język"),locales),choice("theme",lang("Theme","Motyw"),theme)),
      check(lang("Expose status as Home Assistant states","Udostępnij stany w Home Assistant"),
        config.home_assistant_states,checked=>{config.home_assistant_states=checked;}),
      check(lang("Accept commands from Home Assistant automations","Zezwól na polecenia z automatyzacji"),
        config.automation_commands,checked=>{config.automation_commands=checked;}),
      ...recipients.map(name=>check(name,config.notifications.includes(name),checked=>{
        config.notifications=checked?[...config.notifications,name]:config.notifications.filter(x=>x!==name);
      })))
  );
  const save=node("button",lang("Save settings","Zapisz ustawienia"),"button primary");
  form.append(el("div","full",save));
  form.addEventListener("submit",async event => {
    event.preventDefault();
    for (const [key,input] of controls) config[key]=input.type==="number"?Number(input.value):input.value;
    config.backup_location ||= null;
    try {
      await api("settings","PUT",config);
      show(lang("Settings saved","Zapisano ustawienia"));
      await loadStatus(true);
    } catch (error) { show(t(error.message),true); }
  });
  return form;
}

function renderRows(kind, rows) {
  const section=node("section",undefined,"rows");
  const paint=()=>{
    section.replaceChildren(...rows.filter(row=>kind!=="logs" || !logLevel || row.level===logLevel).map(row=>{
      if (kind==="history") return el("article","entry",
        el("div","",node("strong",row.component),node("span",date(row.date))),
        el("div","",node("strong",(row.installed||"—")+" → "+(row.target||"—")),
          node("span",row.seconds + " s · " + (row.backup || "—")),
          node("span",row.restart ? lang("Restart required","Wymagany restart") : "")),
        el("div","",node("strong",t(row.result)),node("span",row.error ? t(row.error) : "")));
      if (kind==="backups") return el("article","entry",
        el("div","",node("strong",row.name),node("span",date(row.date))),
        el("div","",node("strong",t(row.type)),node("span",bytes(row.size_bytes)),node("span",row.session||"")),
        node("strong",t(row.status)));
      return el("article","entry",node("strong",t(row.code)),node("span",date(row.date)),node("strong",t(row.level)));
    }));
    if (!section.children.length) section.append(node("p",lang("No entries","Brak wpisów"),"empty"));
  };
  const toolbar=node("div",undefined,"toolbar");
  if (kind==="history") toolbar.append(
    link(lang("Export CSV","Eksport CSV"),"./api/history.csv","button"),
    link(lang("Export JSON","Eksport JSON"),"./api/history.json","button"));
  if (kind==="backups") toolbar.append(button(lang("Create backup","Utwórz kopię"),()=>command("backup")));
  if (kind==="logs") {
    const level=select([["",lang("All levels","Wszystkie poziomy")],...["info","warning","error"].map(i=>[i,t(i)])],logLevel);
    level.setAttribute("aria-label",lang("Log level","Poziom logów"));
    level.addEventListener("change",()=>{logLevel=level.value;paint();});
    toolbar.append(level);
  }
  paint();
  return el("div","",toolbar,section);
}

function paintConnection() {
  const status = $("status");
  const online = data.system.healthy && !requestFailed;
  status.dataset.state = requestFailed ? "offline" : data.paused ? "paused" : online ? "online" : "checking";
  status.textContent = requestFailed ? lang("Disconnected","Brak połączenia")
    : data.paused ? lang("Paused","Wstrzymano")
    : online ? lang("Connected","Połączono") : lang("Checking system","Sprawdzanie systemu");
}

function header() {
  document.documentElement.lang=data.settings.language;
  document.documentElement.dataset.theme=data.settings.theme;
  $("subtitle").textContent=lang("Home Assistant OS maintenance","Serwisowanie Home Assistant OS");
  $("close-dialog").textContent=lang("Close","Zamknij");
  paintConnection();
  $("navigation").replaceChildren(...Object.entries(tabs).map(([key,values])=>{
    const item=button(values[Number(pl())],()=>{ active=key; header(); void render(); });
    if (active===key) item.setAttribute("aria-current","page");
    return item;
  }));
}
async function render() {
  const selected=active;
  const content=$("content");
  const showPage = view => content.replaceChildren(node("h2",tabs[selected][Number(pl())],"page-title"),view);
  try {
    if (selected==="overview") content.replaceChildren(overview());
    else if (selected==="updates") showPage(updates());
    else if (selected==="settings") {
      options=await api("options").catch(()=>({}));
      if (active===selected) showPage(settingsView());
    } else {
      const rows=await api(selected);
      if (active===selected) showPage(renderRows(selected,rows));
    }
  } catch (error) {
    if (active===selected) content.replaceChildren(node("p",t(error.message),"notice error"));
  }
}
async function loadStatus(force=false) {
  const request = ++statusRequest;
  try {
    const fresh = await api("status");
    if (request !== statusRequest) return;
    const oldLanguage = data?.settings.language;
    const init = !data;
    data=fresh;
    requestFailed=false;
    paintConnection();
    if (init || force || oldLanguage!==data.settings.language) {
      header();
      await render();
    } else if (active==="overview") {
      paintOverview($("content"));
    }
  } catch {
    if (request !== statusRequest) return;
    requestFailed=true;
    if (data) paintConnection();
    if (!data) $("content").replaceChildren(node("p",lang("Unable to connect","Brak połączenia"),"notice error"));
  }
}
void loadStatus(true);
window.setInterval(()=>{ if (!document.hidden && active === "overview") void loadStatus(); },3000);
