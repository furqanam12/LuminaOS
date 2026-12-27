/* LuminaOS client library (shared by shell and apps) */
(function () {
  /* Apply the cached motion preference before the async settings fetch so
     reduced-motion entry animations never play on first paint. */
  try {
    const m = localStorage.getItem('lumina-motion');
    if (m === 'subtle' || m === 'off') {
      const h = document.documentElement;
      h.classList.add('reduce-motion');
      h.classList.add(m === 'subtle' ? 'motion-subtle' : 'motion-off');
    }
  } catch (_) {}
  const P = {
    search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    taskview: '<rect x="3" y="6" width="13" height="13" rx="2.5"/><path d="M8 3h10.5A2.5 2.5 0 0 1 21 5.5V16"/>',
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 21h4"/>',
    belloff: '<path d="M6 16V11a6 6 0 0 1 9.5-4.9M18 11v5l1.5 2H8"/><path d="M10 21h4M3 3l18 18"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.3" r=".9" fill="currentColor"/>',
    ethernet: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4M7 9h1M11 9h2M16 9h1"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    volume: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6M18.2 6.5a8 8 0 0 1 0 11"/>',
    volumex: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
    volumelow: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6"/>',
    monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    contrast: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
    bluetooth: '<path d="M7 7l10 10-5 4V3l5 4L7 17"/>',
    focus: '<path d="M12 3a9 9 0 1 0 9 9"/><path d="M15 3.5l2 2 3.5-3.5"/>',
    scissors: '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 16.5L19 4M16 16.5L5 4"/>',
    snip: '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 0 1-4 0v-.1A1.7 1.7 0 0 0 7 19.4a1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 1.2 14H1a2 2 0 0 1 0-4h.1A1.7 1.7 0 0 0 2.6 7a1.6 1.6 0 0 0-.3-1.8l-.1-.1A2 2 0 1 1 5 2.3l.1.1a1.6 1.6 0 0 0 1.8.3H7a1.7 1.7 0 0 0 1-1.5V1a2 2 0 0 1 4 0v.1A1.7 1.7 0 0 0 16.9 2.6a1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V7a1.7 1.7 0 0 0 1.5 1H23a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" transform="translate(1.2 1.2) scale(.9)"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    power: '<path d="M12 3v8"/><path d="M6.6 6.6a8 8 0 1 0 10.8 0"/>',
    restart: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3 4v4.5h4.5"/>',
    sleep: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    hibernate: '<path d="M2 12h20M12 2v20"/><path d="M20 16l-4-4 4-4M4 8l4 4-4 4M16 4l-4 4-4-4M8 20l4-4 4 4"/>',
    logout: '<path d="M14 4h4.5A1.5 1.5 0 0 1 20 5.5v13a1.5 1.5 0 0 1-1.5 1.5H14"/><path d="M10 8l-4 4 4 4M6 12h10"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 20.5a8 8 0 0 1 16 0"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14a6.5 6.5 0 0 1 3.5 6"/>',
    chevr: '<path d="M9 5l7 7-7 7"/>', chevl: '<path d="M15 5l-7 7 7 7"/>', chevd: '<path d="M5 9l7 7 7-7"/>', chevu: '<path d="M5 15l7-7 7 7"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>', minus: '<path d="M5 12h14"/>', plus: '<path d="M12 5v14M5 12h14"/>',
    max: '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    restore: '<rect x="4.5" y="8" width="11.5" height="11.5" rx="2"/><path d="M8 5h9.5A2.5 2.5 0 0 1 20 7.5V16"/>',
    backup: '<ellipse cx="12" cy="5.5" rx="7.5" ry="2.5"/><path d="M4.5 5.5v6c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-6"/><path d="M4.5 11.5v6c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-6"/>',
    folder: '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.5h7.5A2.5 2.5 0 0 1 21 10v7.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
    file: '<path d="M6 3h8l5 5v11.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.5v-15A1.5 1.5 0 0 1 6.5 3z"/><path d="M14 3v5h5"/>',
    filetext: '<path d="M6 3h8l5 5v11.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.5v-15A1.5 1.5 0 0 1 6.5 3z"/><path d="M14 3v5h5M8.5 13h7M8.5 16.5h7"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="9" cy="9.5" r="1.8"/><path d="M21 15.5l-5-5L5 20"/>',
    music: '<path d="M9 18V5.5l11-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2.5"/><path d="M16 10.5l5-3v9l-5-3"/>',
    download: '<path d="M12 4v11M7 10.5l5 5 5-5M4.5 20h15"/>',
    desktop: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    home: '<path d="M3.5 10.5L12 3.5l8.5 7V19a1.5 1.5 0 0 1-1.5 1.5h-4.5v-6h-5v6H5A1.5 1.5 0 0 1 3.5 19z"/>',
    star: '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    trash: '<path d="M4 6.5h16M9.5 6.5V4.5h5v2M6 6.5l1 13a1.5 1.5 0 0 0 1.5 1.5h7a1.5 1.5 0 0 0 1.5-1.5l1-13"/>',
    copy: '<rect x="8.5" y="8.5" width="12" height="12" rx="2"/><path d="M15.5 8.5V5A1.5 1.5 0 0 0 14 3.5H5A1.5 1.5 0 0 0 3.5 5v9A1.5 1.5 0 0 0 5 15.5h3.5"/>',
    cut: '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 16.5L19 4M16 16.5L5 4"/>',
    paste: '<rect x="5" y="4.5" width="14" height="16.5" rx="2"/><rect x="9" y="3" width="6" height="3.5" rx="1"/>',
    rename: '<path d="M4 20h4L19.5 8.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M14.5 7.5l3 3"/>',
    edit: '<path d="M4 20h4L19.5 8.5a2.1 2.1 0 0 0-3-3L5 17v3z"/>',
    share: '<circle cx="18" cy="5.5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="18.5" r="2.5"/><path d="M8.2 10.8l7.6-4M8.2 13.2l7.6 4"/>',
    sort: '<path d="M7 4v16M3.5 16.5L7 20l3.5-3.5M17 20V4M13.5 7.5L17 4l3.5 3.5"/>',
    grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    list: '<path d="M8.5 6h12M8.5 12h12M8.5 18h12"/><circle cx="4.2" cy="6" r=".9" fill="currentColor"/><circle cx="4.2" cy="12" r=".9" fill="currentColor"/><circle cx="4.2" cy="18" r=".9" fill="currentColor"/>',
    more: '<circle cx="5.5" cy="12" r="1.2" fill="currentColor"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/><circle cx="18.5" cy="12" r="1.2" fill="currentColor"/>',
    refresh: '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20.5 4v4.5H16"/>',
    left: '<path d="M19 12H5M11 6l-6 6 6 6"/>', right: '<path d="M5 12h14M13 6l6 6-6 6"/>', up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    drive: '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2.2-7.2A1.5 1.5 0 0 1 8.6 4.7h6.8a1.5 1.5 0 0 1 1.4 1.1L19 13"/><circle cx="16.5" cy="16.5" r=".9" fill="currentColor"/>',
    usb: '<rect x="7" y="9" width="10" height="12" rx="2"/><path d="M9 9V3.5h6V9M10.5 6h0M13.5 6h0"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.8" r=".9" fill="currentColor"/>',
    apps: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="3.25"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    shield: '<path d="M12 3l7.5 3v5.5c0 4.5-3.2 8.2-7.5 9.5-4.3-1.3-7.5-5-7.5-9.5V6z"/>',
    palette: '<path d="M12 3a9 9 0 0 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-1.1-.9-1.4-.9-2.5 0-.9.7-1.6 1.7-1.6H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z"/><circle cx="7.5" cy="11.5" r="1.1" fill="currentColor"/><circle cx="10" cy="7.5" r="1.1" fill="currentColor"/><circle cx="15" cy="7.5" r="1.1" fill="currentColor"/>',
    cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5"/>',
    memory: '<rect x="3" y="7" width="18" height="10" rx="1.5"/><path d="M7 7v10M11 7v10M15 7v10M5 20v-3M19 20v-3"/>',
    disk: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    rocket: '<path d="M12 15l-3-3c1.5-4.5 4.5-8 10-9-1 5.5-4.5 8.5-9 10z"/><path d="M9 12H5l2.5-3.5H11M12 15v4l3.5-2.5V13"/><path d="M6 16c-1.5 1-2 3.5-2 4 .5 0 3-.5 4-2"/>',
    puzzle: '<path d="M10 4a2 2 0 0 1 4 0v1.5h4.5V10H17a2 2 0 0 0 0 4h1.5v4.5H14V17a2 2 0 0 0-4 0v1.5H5.5V14H7a2 2 0 0 0 0-4H5.5V5.5H10z"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    battery: '<rect x="2.5" y="7" width="17" height="10" rx="2.5"/><path d="M21.5 10.5v3"/><rect x="5" y="9.5" width="9" height="5" rx="1" fill="currentColor"/>',
    'battery-charging': '<rect x="2.5" y="7" width="17" height="10" rx="2.5"/><path d="M21.5 10.5v3"/><path d="M12.5 8.5L9 12.5h3l-1 3 3.5-4h-3z" fill="currentColor" stroke="none"/>',
    'battery-low': '<rect x="2.5" y="7" width="17" height="10" rx="2.5"/><path d="M21.5 10.5v3"/><rect x="5" y="9.5" width="3" height="5" rx="1" fill="currentColor"/>',
    keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h0M9.5 10h0M13 10h0M16.5 10h0M7 14h10"/>',
    mouse: '<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 7v3"/>',
    printer: '<path d="M6.5 9V3.5h11V9"/><rect x="3" y="9" width="18" height="8" rx="2"/><rect x="6.5" y="14" width="11" height="6.5" rx="1"/>',
    android: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    windows: '<rect x="3.5" y="3.5" width="7.5" height="7.5" rx="1.2"/><rect x="13" y="3.5" width="7.5" height="7.5" rx="1.2"/><rect x="3.5" y="13" width="7.5" height="7.5" rx="1.2"/><rect x="13" y="13" width="7.5" height="7.5" rx="1.2"/>',
    update: '<path d="M20 12a8 8 0 0 1-14.3 4.9M4 12a8 8 0 0 1 14.3-4.9"/><path d="M18.5 3v4.5H14M5.5 21v-4.5H10"/>',
    bag: '<path d="M5 8h14l-1.2 11.5A1.7 1.7 0 0 1 16.1 21H7.9a1.7 1.7 0 0 1-1.7-1.5z"/><path d="M9 10V6.5a3 3 0 0 1 6 0V10"/>',
    eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    external: '<path d="M14 4h6v6M20 4l-9 9M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
    play: '<path d="M7 4.5v15l12.5-7.5z"/>', pause: '<path d="M8 5v14M16 5v14"/>',
    sparkle: '<path d="M12 3c.8 4.6 2.4 6.2 7 7-4.6.8-6.2 2.4-7 7-.8-4.6-2.4-6.2-7-7 4.6-.8 6.2-2.4 7-7z"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    layout: '<rect x="3.5" y="4" width="17" height="16" rx="2.5"/><path d="M12 4v16M12 12h8.5"/>',
    access: '<circle cx="12" cy="4.5" r="1.8"/><path d="M5 8.5l7 1.5 7-1.5M12 10v4.5l-3.5 6.5M12 14.5l3.5 6.5"/>',
    language: '<path d="M4 5h8M8 3v2M5.5 5c.5 3.5 3 6.5 6.5 8M10.5 5c-.5 3.5-2.5 6-6.5 8"/><path d="M12.5 21l4-10 4 10M14 17.5h5"/>',
    pin: '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
    sliders: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    leaf: '<path d="M5 19c0-8 5-14 15-15-1 10-7 15-15 15z"/><path d="M5 19l7-7"/>',
    terminal: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M7 9l3 3-3 3M12.5 15h4.5"/>',
    hdd: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3 14h18"/><circle cx="17" cy="16.5" r=".9" fill="currentColor"/>',
    pinned: '<path d="M9 4h6l-1 6 3 3H7l3-3zM12 13v8"/>',
    filter: '<path d="M4 5h16l-6 7.5V19l-4 1.5v-8z"/>',
    zoomin: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5M8 11h6M11 8v6"/>',
    zoomout: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5M8 11h6"/>',
    rotate: '<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 3.5V8h4.5"/>',
    bolt: '<path d="M13 2.5L4.5 13.5H11l-1 8 8.5-11H12z"/>',
    send: '<path d="M21 3L10 14M21 3l-7 18-4-7-7-4z"/>',
    save: '<path d="M5 3.5h11l4 4V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19V5a1.5 1.5 0 0 1 1-1.5z"/><path d="M8 3.5V8h7V3.5M7.5 20.5v-6h9v6"/>',
    undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    redo: '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    bold: '<path d="M7 4.5h6a3.75 3.75 0 0 1 0 7.5H7zM7 12h7a4 4 0 0 1 0 8H7z"/>',
    tab: '<rect x="3" y="5" width="18" height="15" rx="2.5"/><path d="M3 9.5h8V5"/>',
    timer: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 1.5M10 2.5h4"/>',
    window: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 8.5h18"/>',
    region: '<rect x="4" y="4" width="16" height="16" rx="1.5" stroke-dasharray="3 2.5"/>',
    fullscreen: '<path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15"/>',
    note: '<rect x="4.5" y="3" width="15" height="18" rx="2.5"/><path d="M8.5 8h7M8.5 12h7M8.5 16h4"/>',
    calc: '<rect x="5" y="2.5" width="14" height="19" rx="2.5"/><rect x="8" y="5.5" width="8" height="4" rx="1"/><path d="M8.5 13h0M12 13h0M15.5 13h0M8.5 17h0M12 17h0M15.5 17h0"/>',
  };
  function icon(name, cls) {
    const p = P[name] || P.apps;
    return `<svg class="${cls || 'ic'}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" shape-rendering="geometricPrecision" aria-hidden="true" focusable="false">${p}</svg>`;
  }

  const qs = new URLSearchParams(location.search);
  function srgbLum(rgb) {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2]);
  }
  function contrastRatio(a, b) {
    const la = srgbLum(a), lb = srgbLum(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  }
  function hexRgb(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return [255, 55, 95];
    return [0, 2, 4].map(i => parseInt(m[1].substr(i, 2), 16));
  }
  function rgbHex(rgb) { return '#' + rgb.map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join(''); }
  function solidAccent(rgb, target) {
    let c = rgb.slice(), guard = 0;
    while (contrastRatio(c, [255, 255, 255]) < target && guard++ < 60) c = c.map(v => v * 0.94);
    return rgbHex(c);
  }
  function readableAccent(rgb, bgRgb, target) {
    if (contrastRatio(rgb, bgRgb) >= target) return rgbHex(rgb);
    const towardWhite = srgbLum(bgRgb) < 0.5;
    let c = rgb.slice(), guard = 0;
    while (contrastRatio(c, bgRgb) < target + 0.05 && guard++ < 60) {
      c = c.map(v => towardWhite ? Math.min(255, v + (255 - v) * 0.12) : v * 0.9);
    }
    return rgbHex(c);
  }
  const TRANSLATIONS = {
    en: { welcome: 'Welcome', settings: 'Settings', cancel: 'Cancel', save: 'Save', ok: 'OK', yes: 'Yes', no: 'No' },
    ur: { welcome: 'خوش آمدید', settings: 'ترتیبات', cancel: 'منسوخ', save: 'محفوظ کریں', ok: 'ٹھیک ہے', yes: 'ہاں', no: 'نہیں' }
  };
  // Internal runOp error strings are kept as stable English codes and
  // localized on the way out so callers always receive translated text.
  const OP_ERROR_KEYS = {
    'Request failed': ['op.request_failed', 'Request failed'],
    'The operation is taking too long. Check Activity Centre for its status.': ['op.timeout', 'The operation is taking too long. Check Activity Centre for its status.'],
    'Lost track of the operation': ['op.lost_track', 'Lost track of the operation'],
  };
  // App ids -> catalogue keys, so the shell can show app names in the chosen
  // language even though the desktop entries are read under the session locale.
  const APP_KEYS = {
    about: 'about', 'ai-assistant': 'ai', android: 'app.android', calculator: 'calculator', check: 'app.check',
    compat: 'app.compat', files: 'files', install: 'app.install', 'kali-terminal': 'app.kali_terminal',
    maintenance: 'maintenance', notepad: 'notepad', performance: 'performance', photos: 'photos', rescue: 'rescue',
    security: 'security', settings: 'settings', setup: 'app.setup', snip: 'snip', store: 'store', taskmgr: 'taskmgr',
    terminal: 'app.terminal', updates: 'updates', welcome: 'welcome',
    // Display-name aliases: window titles and desktop entries arrive as names.
    'file explorer': 'files', 'task manager': 'taskmgr', 'lumina store': 'store', 'update centre': 'updates',
    'security centre': 'security', 'maintenance & recovery': 'maintenance', 'lumina rescue': 'rescue',
    'ai assistant': 'ai', 'about luminaos': 'about', 'snipping tool': 'snip', 'system check': 'app.check',
    'compatibility wizard': 'app.compat', 'kali terminal': 'app.kali_terminal', 'terminal': 'app.terminal',
    'install luminaos': 'app.install', 'first-run setup': 'app.setup', 'android apps': 'app.android',
    'welcome to luminaos': 'welcome', 'welcome': 'welcome', 'settings': 'settings', 'files': 'files',
    'notepad': 'notepad', 'calculator': 'calculator', 'photos': 'photos', 'performance': 'performance',
  };
  let dialogSeq = 0;
  const L = window.Lumina = {
    icon, icons: P, qs, settings: null, sys: null, geom: null, listeners: {}, ready: false,
    win: qs.get('win') || '',
    /** One catalogue lookup; blank or non-string entries count as missing. */
    _lookup(lang, key) {
      const cat = TRANSLATIONS[lang];
      if (!cat) return null;
      const v = cat[key];
      return typeof v === 'string' && v.trim() !== '' ? v : null;
    },
    /** Fill {placeholders}; unknown placeholders stay visible. */
    _fill(s, vars) {
      if (!vars) return String(s);
      return String(s).replace(/\{(\w+)\}/g, (m, k) => (vars[k] != null ? vars[k] : m));
    },
    /** Plural key for a numeric vars.n: key.one for ±1, key.other otherwise. */
    _pluralKey(key, vars) {
      if (!vars || vars.n == null) return key;
      const n = Number(vars.n);
      if (!isFinite(n)) return key;
      return key + (Math.abs(n) === 1 ? '.one' : '.other');
    },
    /** Translation helper. Usage: L.t('welcome') or L.t('files.items', {n: 3})
        Fallback chain: active language -> English -> the key itself. */
    t(key, vars) {
      const lang = (this.settings && this.settings.language) || 'en';
      const pkey = this._pluralKey(key, vars);
      let s = this._lookup(lang, pkey);
      if (s == null) s = this._lookup('en', pkey);
      if (s == null && pkey !== key) {
        s = this._lookup(lang, key);
        if (s == null) s = this._lookup('en', key);
      }
      if (s == null) s = key;
      return this._fill(s, vars);
    },
    /** Translate with an English fallback for keys the catalogue does not have yet.
        Fallback chain: active language -> English -> fallback (vars filled) -> key. */
    tr(key, fallback, vars) {
      const v = this.t(key, vars);
      if (v && v !== key) return v;
      if (fallback != null) return this._fill(fallback, vars);
      return key;
    },
    /** Escape a dynamic value and isolate it for bidi (mixed Urdu/Latin text). */
    bdi(s) { return '<bdi dir="auto">' + this.esc(s) + '</bdi>'; },
    lang() { return (this.settings && this.settings.language) || 'en'; },
    isRTL() { return this.lang() === 'ur'; },
    /** Localised app name for an /api/apps entry (or an app id). */
    appName(app) {
      const id = typeof app === 'string' ? app : (app && app.id) || '';
      const raw = typeof app === 'string' ? app : ((app && (app.name || app.id)) || '');
      const norm = String(id).replace(/^lumina-/, '').replace(/\.desktop$/, '').trim();
      const key = APP_KEYS[norm] || APP_KEYS[norm.toLowerCase()] || APP_KEYS[String(raw).trim().toLowerCase()];
      if (key) { const v = this.t(key); if (v && v !== key) return v; }
      return raw;
    },
    /** Translate static markup: [data-i18n], [data-i18n-title], [data-i18n-placeholder], [data-i18n-aria], [data-i18n-html]. */
    applyI18n(root) {
      const scope = root && typeof root.querySelectorAll === 'function' ? root : document;
      const each = (sel, fn) => scope.querySelectorAll(sel).forEach(el => {
        const k = el.getAttribute(sel.slice(1, -1));
        if (!k) return;
        const v = this.t(k);
        if (v !== k) fn(el, v);
      });
      each('[data-i18n]', (el, v) => { el.textContent = v; });
      each('[data-i18n-html]', (el, v) => { el.innerHTML = v; });
      each('[data-i18n-title]', (el, v) => { el.title = v; });
      each('[data-i18n-placeholder]', (el, v) => { el.placeholder = v; });
      each('[data-i18n-aria]', (el, v) => { el.setAttribute('aria-label', v); });
      refreshAutoLabels(scope);
    },
    _fetch(url, opts, ms) {
      // A hung API request used to leave spinners and pages waiting forever;
      // abort after 20 s (long jobs use runOp polling, not one long request).
      const ctl = typeof AbortController !== 'undefined' ? new AbortController() : null;
      const timer = ctl ? setTimeout(() => { try { ctl.abort(); } catch (_) {} }, ms || 20000) : null;
      const o = Object.assign({}, opts || {});
      const outer = o.signal;
      if (ctl) {
        o.signal = ctl.signal;
        // Let callers cancel a request too (e.g. a newer search keystroke).
        if (outer) {
          if (outer.aborted) { try { ctl.abort(); } catch (_) {} }
          else outer.addEventListener('abort', () => { try { ctl.abort(); } catch (_) {} }, { once: true });
        }
      }
      const done = () => { if (timer) clearTimeout(timer); };
      return fetch(url, o).then(r => { done(); return r; }, e => { done(); throw e; });
    },
    _token() {
      // The shell/app host injects the per-session token at document start
      // (window.__LUMINA_TOKEN__); it is never fetched over HTTP or persisted.
      try { return (typeof window !== 'undefined' && window.__LUMINA_TOKEN__) ? String(window.__LUMINA_TOKEN__) : ''; } catch (_) { return ''; }
    },
    async get(path, params, opts) {
      const u = new URL(path, location.origin);
      if (params) Object.entries(params).forEach(([k, v]) => v != null && u.searchParams.set(k, v));
      const h = {};
      const tok = this._token();
      if (tok) h['X-Lumina-Token'] = tok;
      const sig = opts && opts.signal;
      const ms = opts && opts.timeoutMs;
      let r = await this._fetch(u, { headers: h, signal: sig }, ms);
      const ct = r.headers.get('content-type') || '';
      return ct.includes('json') ? r.json() : r.text();
    },
    async post(path, body, opts) {
      const h = { 'Content-Type': 'application/json' };
      const tok = this._token();
      if (tok) h['X-Lumina-Token'] = tok;
      const r = await this._fetch(path, { method: 'POST', headers: h, body: JSON.stringify(body || {}) }, opts && opts.timeoutMs);
      return r.json().catch(() => ({}));
    },
    on(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); },
    emit(ev, data) { (this.listeners[ev] || []).forEach(f => { try { f(data); } catch (e) { L.log('listener error (' + ev + '): ' + ((e && (e.stack || e.message)) || e)); } }); },
    tokenUrl(url) {
      // Append the per-session token for binary endpoints consumed from <img>
      // tags (fs/raw), which cannot set HTTP headers.
      const tok = this._token();
      if (!tok) return url;
      return url + (url.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(tok);
    },
    /* Start an Activity Centre operation and resolve with its final verified result. */
    async runOp(path, body, opts = {}) {
      const r = await this._runOp(path, body, opts);
      if (r && !r.ok && r.error) {
        const k = OP_ERROR_KEYS[r.error];
        if (k) r.error = this.tr(k[0], k[1]);
      }
      return r;
    },
    async _runOp(path, body, opts = {}) {
      const r = await this.post(path, body || {});
      if (!r || !r.ok) return r || { ok: false, error: 'Request failed' };
      if (!r.opId) return r; // already finished synchronously
      const opId = r.opId;
      if (opts.signal) opts.signal.opId = opId;
      const deadline = Date.now() + (opts.timeoutMs || 30 * 60 * 1000);
      let misses = 0;
      while (true) {
        if (Date.now() > deadline) return { ok: false, error: 'The operation is taking too long. Check Activity Centre for its status.', opId };
        await new Promise(res => setTimeout(res, opts.interval || 700));
        const q = await this.get('/api/ops', { id: opId }).catch(() => null);
        const op = q && q.operation;
        if (!op) {
          misses++;
          if (misses >= 5) return { ok: false, error: 'Lost track of the operation', opId };
          continue;
        }
        misses = 0;
        if (opts.onProgress) { try { opts.onProgress(op); } catch (_) {} }
        if (['completed', 'failed', 'cancelled'].includes(op.status)) {
          const result = Object.assign({}, op.result || {}, {
            ok: op.status === 'completed',
            status: op.status,
            cancelled: op.status === 'cancelled',
            error: op.error || undefined,
            preserved: op.preserved || undefined,
            operation: op,
          });
          return result;
        }
      }
    },
    ui: {
      button(label, opts = {}) {
        const cls = ['btn', opts.primary ? 'primary' : '', opts.small ? 'small' : '', opts.danger ? 'danger' : ''].filter(Boolean).join(' ');
        return `<button class="${cls}" type="button" ${opts.id ? `id="${L.esc(opts.id)}"` : ''} ${opts.disabled ? 'disabled' : ''} aria-label="${L.esc(opts.aria || label)}">${opts.icon ? L.icon(opts.icon) : ''}${L.esc(label)}</button>`;
      },
      pill(text, tone = '') { return `<span class="pill ${L.esc(tone)}">${L.esc(text)}</span>`; },
      progress(pct, indeterminate = false) {
        return `<div class="bar ${indeterminate ? 'indet' : ''}" role="progressbar" aria-valuenow="${indeterminate ? '' : Math.round(pct || 0)}"><i ${indeterminate ? '' : `style="width:${Math.max(0, Math.min(100, pct || 0))}%" `}></i></div>`;
      },
      empty(text) { return `<div class="empty" role="status">${L.esc(text)}</div>`; },
      error(text) { return `<div class="msg err" role="alert">${L.esc(text)}</div>`; },
      card(title, body) { return `<div class="card"><h3>${L.esc(title)}</h3>${body}</div>`; },
    },
    native(cmd, extra) {
      try { window.webkit.messageHandlers.lumina.postMessage(JSON.stringify(Object.assign({ cmd }, extra || {}))); } catch (e) { }
    },
    log(...args) {
      try {
        const msg = args.map(a => {
          if (a instanceof Error) return a.stack || a.message;
          if (typeof a === 'string') return a;
          try { return JSON.stringify(a); } catch (_) { return String(a); }
        }).join(' ');
        window.webkit.messageHandlers.lumina.postMessage(JSON.stringify({ cmd: 'log', msg }));
      } catch (e) { }
    },
    _native(m) { if (m.event === 'geom') { this.geom = m.data; this.applyGeom(); } this.emit(m.event, m.data); },
    launch(id, args) {
      return this.post('/api/launch', { id, args: args || [] }).then(r => {
        if (!r || !r.ok) this.notify(this.tr('launch.failed', 'Could not open the app'), (r && r.error) || this.tr('launch.failed_text', 'The app could not be started.'), 'apps', 'LuminaOS');
        return r;
      }).catch(e => {
        this.notify(this.tr('launch.failed', 'Could not open the app'), (e && e.message) || this.tr('launch.failed_text', 'The app could not be started.'), 'apps', 'LuminaOS');
        return { ok: false, error: String((e && e.message) || e) };
      });
    },
    app(name, args) {
      return this.post('/api/app/open', { id: name, args: args || [] }).then(r => {
        if (!r || !r.ok) this.notify(this.tr('launch.failed', 'Could not open the app'), (r && r.error) || this.tr('launch.failed_text', 'The app could not be started.'), 'apps', 'LuminaOS');
        return r;
      }).catch(e => {
        this.notify(this.tr('launch.failed', 'Could not open the app'), (e && e.message) || this.tr('launch.failed_text', 'The app could not be started.'), 'apps', 'LuminaOS');
        return { ok: false, error: String((e && e.message) || e) };
      });
    },
    ui(cmd, extra) { return this.post('/api/ui', Object.assign({ cmd }, extra || {})).catch(() => ({ ok: false })); },
    notify(title, body, icon, app) { return this.post('/api/notify', { title, body, icon, app }).catch(() => ({ ok: false })); },
    async setSettings(patch) {
      const opts = arguments[1];
      const previous = this.settings, optimistic = Object.assign({}, previous, patch);
      this.settings = optimistic; this.applySettings();
      try {
        const s = await this.post('/api/settings', patch);
        if (!s || s.error || typeof s.theme !== 'string') throw new Error(s && s.error || this.tr('settings.save_failed', 'Could not save settings'));
        this.settings = s; this.applySettings(); this.emit('settings', s);
        return s;
      } catch (e) {
        if (this.settings === optimistic) { this.settings = previous; this.applySettings(); }
        // Surface save failures (disk full, validation) instead of silently
        // flipping the toggle back; callers that show their own message can
        // pass {silent: true}.
        if (!(opts && opts.silent)) {
          try {
            const p = this.notify(this.tr('settings.save_failed', 'Could not save settings'),
              (e && e.message) || this.tr('settings.save_failed_text', 'Your change was not saved. Check disk space and try again.'),
              'lumina-settings', this.tr('settings', 'Settings'));
            if (p && typeof p.catch === 'function') p.catch(() => {});
          } catch (_) {}
        }
        throw e;
      }
    },
    /** Set the wallpaper from either a bundled name ("aurora.jpg") or a file
     *  path ("/home/me/Pictures/x.jpg", "~/Pictures/x.jpg").  Resolves with
     *  the applied name and rejects with a sentence that can be shown. */
    async wallpaper(target) {
      if (!target) throw new Error(this.tr('wallpaper.no_picture', 'No picture selected'));
      let t = String(target).trim().replace(/^file:\/\//i, '');
      if (!t) throw new Error(this.tr('wallpaper.no_picture', 'No picture selected'));
      const home = ((this.sys || {}).home || '').replace(/\/+$/, '');
      // Expand a leading ~ ourselves when we know the home folder; the API
      // also expands it, but routing needs the slash to see a file path.
      if (t === '~') t = home || t;
      else if (/^~[\\/]/.test(t)) t = (home || '~') + t.slice(1);
      // Anything with a directory component is a picture on disk, not a
      // bundled name.  "~/Pictures/a.jpg" and "Pictures/a.jpg" used to fall
      // into the bundled branch and silently apply a name that does not exist.
      const isAbs = t.startsWith('/') || /^[A-Za-z]:[\\/]/.test(t);
      const isPath = isAbs || /[\\/]/.test(t);
      if (!isPath) {
        await this.setSettings({ wallpaper: t });
        return t;
      }
      if (home && !isAbs) t = home + '/' + t.replace(/^\.\//, '');
      const r = await this.post('/api/wallpaper/upload', { path: t });
      if (!r || !r.ok) throw new Error((r && r.error) || this.tr('wallpaper.set_failed', 'Could not set that picture'));
      const s = this.settings || {};
      this.settings = Object.assign({}, s, { wallpaper: r.wallpaper });
      this.applySettings();
      this.emit('settings', this.settings);
      return r.wallpaper;
    },

    applyGeom() {
      const g = this.geom || { w: screen.width, h: screen.height };
      const w = g.w + 'px', h = g.h + 'px';
      // The shell re-sends the geometry every 1.2s to keep views alive; writing
      // the same custom properties again would invalidate the whole page.
      if (this._geomW === w && this._geomH === h) return;
      this._geomW = w; this._geomH = h;
      const r = document.documentElement.style;
      r.setProperty('--scr-w', w); r.setProperty('--scr-h', h);
    },
    motionLevel() {
      const s = this.settings || {};
      // Effective motion: user's saved accessibility choice capped by the power
      // profile (server-computed effectiveMotionLevel). The saved choice itself
      // is never changed by power profiles.
      if (s.effectiveMotionLevel === 'full' || s.effectiveMotionLevel === 'subtle' || s.effectiveMotionLevel === 'off') return s.effectiveMotionLevel;
      if (s.motionLevel === 'full' || s.motionLevel === 'subtle' || s.motionLevel === 'off') return s.motionLevel;
      return s.reduceMotion ? 'off' : 'full';
    },
    savedMotionLevel() {
      const s = this.settings || {};
      if (s.motionLevel === 'full' || s.motionLevel === 'subtle' || s.motionLevel === 'off') return s.motionLevel;
      return s.reduceMotion ? 'off' : 'full';
    },
    motionOn() { return this.motionLevel() === 'full' && !(this.motion && this.motion.osReduced()); },
    applySys() {
      const sys = this.sys || {};
      const gpu = ((sys.gpu || '') + ' ' + (sys.gpuRenderer || '')).toString().toLowerCase();
      const soft = !!sys.softwareGL || /llvmpipe|softpipe|swrast|virgl|swiftshader|software|mesa offscreen/.test(gpu);
      document.documentElement.classList.toggle('software-gpu', soft);
    },
    applySettings() {
      const s = this.settings; if (!s) return;
      const h = document.documentElement;
      const ur = s.language === 'ur';
      h.dir = ur ? 'rtl' : 'ltr';
      h.lang = ur ? 'ur' : 'en';
      const level = this.motionLevel();
      // Subtle and Off both disable JS-driven motion (dock zoom, genie paths),
      // while the CSS classes decide how much visual transition remains.
      s.reduceMotion = level !== 'full';
      h.classList.toggle('reduce-motion', level !== 'full');
      h.classList.toggle('motion-subtle', level === 'subtle');
      h.classList.toggle('motion-off', level === 'off');
      try { localStorage.setItem('lumina-motion', level); } catch (_) {}
      h.classList.toggle('dark', s.theme !== 'light');
      h.classList.toggle('light', s.theme === 'light');
      h.classList.toggle('no-transparency', s.transparency === false);
      h.classList.toggle('no-shadows', s.perfShadows === false);
      h.classList.toggle('high-contrast', !!s.highContrast);
      h.classList.toggle('strong-focus', !!s.strongFocus);
      // Shell pages (no ?m= app marker) scale their own type/controls from
      // --ui-scale; app windows use body zoom below.
      h.classList.toggle('shell', !L.qs.has('m'));
      if (this.motion && this.motion.sync) this.motion.sync();
      // Language and RTL support
      const lang = s.language || 'en';
      h.setAttribute('lang', lang);
      h.setAttribute('dir', lang === 'ur' ? 'rtl' : 'ltr');
      document.body.setAttribute('lang', lang);
      document.body.setAttribute('dir', lang === 'ur' ? 'rtl' : 'ltr');
      // Re-translate static markup and let pages re-render dynamic text when
      // the language changes (or on the first settings load).
      if (this._lang !== lang) {
        this._lang = lang;
        this.applyI18n();
        if (this.i18nFailed) this.showI18nNotice();
        this.emit('i18n', { language: lang, rtl: lang === 'ur' });
      }
      const scale = Math.max(80, Math.min(150, Number(s.uiScale) || 100)) / 100;
      h.style.setProperty('--ui-scale', String(scale));
      // Scale app windows only. Shell windows are positioned with screen
      // coordinates, so zooming them would invalidate hit regions.
      if (document.body && L.qs.has('m')) document.body.style.zoom = scale === 1 ? '' : String(scale);
      const a = s.accent || '#ff375f';
      const rgb = hexRgb(a);
      h.style.setProperty('--accent', a);
      h.style.setProperty('--accent-rgb', rgb.join(','));
      h.style.setProperty('--accent-2', `rgb(${rgb.map(c => Math.min(255, c + 40)).join(',')})`);
      // Solid accent fills carry white text: darken the accent until it meets
      // WCAG AA (4.5:1) so buttons, chips and badges stay readable.
      h.style.setProperty('--accent-solid', solidAccent(rgb, 5.0));
      h.style.setProperty('--accent-solid-hover', solidAccent(rgb, 4.5));
      // Focus ring must stay visible against the page background (3:1).
      const bgRgb = s.theme === 'light' ? [243, 243, 246] : [18, 18, 24];
      h.style.setProperty('--focus-ring', contrastRatio(rgb, bgRgb) >= 3 ? a : (s.theme === 'light' ? '#1c1c22' : '#f2f2f7'));
      // Accent-coloured text (links, section letters) must stay readable on
      // the page background in both themes.
      h.style.setProperty('--accent-text', readableAccent(rgb, bgRgb, 4.5));
      const wv = encodeURIComponent(s.wallpaper);
      const wurl = this.tokenUrl("/api/wallpaper/file?name=" + wv);
      const sw = (this.geom && this.geom.w) || screen.width, sh = (this.geom && this.geom.h) || screen.height;
      // Narrow shell strips (top bar, dock) only need a half-resolution blur:
      // CSS scales it back to screen size, and decoding a quarter of the
      // pixels saves ~5 MB per window on software rendering.
      const bs = Number((document.body && document.body.dataset && document.body.dataset.blurScale) || 1);
      const bw = Math.max(1, Math.round(sw * bs)), bh = Math.max(1, Math.round(sh * bs));
      const burl = this.tokenUrl(`/api/wallpaper/blur?name=${wv}&theme=${encodeURIComponent(s.theme || "dark")}&w=${bw}&h=${bh}`);
      h.style.setProperty('--wall-blur', s.transparency === false ? 'none' : `url("${burl}")`);
      h.style.setProperty('--wall', `url("${wurl}")`);
      const themeKey = s.theme + '|' + s.accent;
      if (this._themeKey && this._themeKey !== themeKey) {
        h.classList.add('theme-shift');
        clearTimeout(this._themeTimer);
        this._themeTimer = setTimeout(() => h.classList.remove('theme-shift'), 280);
      }
      this._themeKey = themeKey;
      this.applyGeom();
    },
    appIcon(app) {
      if (!app) return '/ui/img/apps/launchpad.svg';
      const id = typeof app === 'string' ? app : app.id;
      if (id && id.startsWith('lumina-')) return '/ui/img/apps/' + id.replace('lumina-', '').replace('.desktop', '') + '.svg';
      const map = { 'firefox-esr.desktop': 'browser', 'firefox.desktop': 'browser' };
      if (map[id]) return '/ui/img/apps/' + map[id] + '.svg';
      const ic = typeof app === 'string' ? '' : app.icon;
      return ic ? this.tokenUrl('/api/icon?size=128&name=' + encodeURIComponent(ic)) : '/ui/img/apps/launchpad.svg';
    },
    /* Icon/image loader that never leaves a broken-image glyph behind.
       A single transient failure (a 429 while the session is still starting,
       a thumbnail race) used to stick for the whole session, which is how the
       dock ended up full of empty boxes.  Retry a few times with backoff, then
       fall back to a generic icon. */
    imgFail(img, fallback) {
      const n = Number(img.dataset.retry || 0);
      if (!img.dataset.src) img.dataset.src = img.getAttribute('src') || '';
      if (n < 4) {
        img.dataset.retry = n + 1;
        const base = img.dataset.src.split('#')[0];
        const url = base + (base.includes('?') ? '&' : '?') + 'r=' + (n + 1);
        setTimeout(() => { img.src = url; }, 250 + n * 600);
        return;
      }
      if (fallback && (img.getAttribute('src') || '').indexOf(fallback) < 0) img.src = fallback;
    },
    connect() {
      // ONE event stream per session, not one per window.
      //
      // WebKit keeps at most six HTTP/1.1 connections per host.  Six shell
      // windows (desktop, topbar, dock, overlay, toasts, perf) plus every open
      // app window each held an always-open /api/events stream, so all six
      // sockets were parked on streams and ordinary requests queued forever:
      // the desktop's /api/fs/places never returned (no desktop icons) and the
      // dock's /api/apps sometimes never did either (a stub of a dock).
      //
      // The desktop window owns the single stream and mirrors every event to
      // the other windows over a BroadcastChannel; app windows are followers
      // too, so opening apps can no longer starve the shell.
      if (this._streamStarted) return;
      this._streamStarted = true;
      let bc = null;
      try { bc = new BroadcastChannel('lumina-events'); } catch (e) { bc = null; }
      this._bc = bc;
      const isOwner = this.win === 'desktop' || !bc;
      if (bc && !isOwner) {
        bc.onmessage = (ev) => {
          const m = ev.data;
          if (!m || typeof m !== 'object') return;
          if (m.event === 'settings') { this.settings = m.data; this.applySettings(); }
          this.emit(m.event, m.data);
        };
        this.emit('connected');
        return;
      }
      // EventSource cannot set headers, so the per-session token goes in the
      // query string; the server never logs query strings.
      const tok = encodeURIComponent(this._token());
      const es = new EventSource('/api/events' + (tok ? '?token=' + tok : ''));
      es.onmessage = (e) => {
        let m; try { m = JSON.parse(e.data); } catch (_) { return; }
        if (m.event === 'settings') { this.settings = m.data; this.applySettings(); }
        this.emit(m.event, m.data);
        if (bc) { try { bc.postMessage(m); } catch (_) { } }
      };
      es.onerror = () => {
        es.close();
        this._streamStarted = false;
        setTimeout(() => this.connect(), 1500);
        this.emit('disconnected');
      };
      es.onopen = () => {
        this.emit('connected');
        // Re-read settings on every (re)connect: a change made while the
        // stream was down -- a new wallpaper, a theme switch -- would
        // otherwise never reach this window.
        this.get('/api/settings').then(s => {
          if (!s || typeof s.theme !== 'string') return;
          this.settings = s; this.applySettings(); this.emit('settings', s);
        }).catch(() => { });
      };
    },
    async init() {
      for (let i = 0; i < 60; i++) {
        try { this.settings = await this.get('/api/settings'); break; } catch (e) { await new Promise(r => setTimeout(r, 300)); }
      }
      if (!this.settings || typeof this.settings.theme !== 'string') {
        // The API did not answer for 18 s: show a visible state instead of
        // silently running with null settings.
        this.settings = null;
        this.apiUnavailable = true;
        try {
          const b = document.createElement('div');
          b.id = 'api-down-banner';
          b.setAttribute('role', 'alert');
          b.setAttribute('data-i18n', 'api.down');
          b.textContent = this.tr('api.down', 'Lumina services are not responding. Some features may be unavailable.');
          b.style.cssText = 'position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:99999;background:#b3261e;color:#fff;padding:8px 14px;border-radius:10px;font:13px system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.35)';
          document.body.appendChild(b);
        } catch (_) {}
      }
      // Load full English + Urdu catalogues from the local API (Master Plan 41)
      const loadI18n = (retried) => this.get('/api/i18n').then(b => {
        if (b && b.languages) { Object.assign(TRANSLATIONS, b.languages); this.applyI18n(); this.emit('i18n', b); return; }
        throw new Error('empty i18n bundle');
      }).catch(() => {
        if (!retried) { setTimeout(() => loadI18n(true), 1500); return; }
        this.i18nFailed = true;
        this.showI18nNotice();
      });
      loadI18n(false);
      this.applySettings();
      this.connect();
      this.native('ready');
      this.ready = true;
      this.get('/api/sys').then(s => { this.sys = s; this.applySys(); this.emit('sys', s); }).catch(() => { });
      return this.settings;
    },

    showI18nNotice() {
      if (this._i18nNoticeShown || this.lang() === 'en') return;
      this._i18nNoticeShown = true;
      try {
        const n = document.createElement('div');
        n.id = 'i18n-notice';
        n.setAttribute('role', 'status');
        n.setAttribute('data-i18n', 'i18n.load_failed');
        n.textContent = this.tr('i18n.load_failed', 'Translations could not be loaded. The interface will stay in English.');
        n.style.cssText = 'position:fixed;left:50%;bottom:64px;transform:translateX(-50%);z-index:99998;background:#5c4400;color:#fff;padding:7px 12px;border-radius:9px;font:12px system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.35)';
        document.body.appendChild(n);
        setTimeout(() => { try { n.remove(); } catch (_) {} }, 12000);
      } catch (_) {}
    },

    /* hit-testing for shell windows: send rectangles of interactive regions */
    hit(sel) {
      const rects = [];
      document.querySelectorAll(sel || '[data-hit]').forEach(el => {
        if (el.offsetParent === null && getComputedStyle(el).position !== 'fixed') return;
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) rects.push([Math.floor(r.left), Math.floor(r.top), Math.ceil(r.width), Math.ceil(r.height)]);
      });
      const key = JSON.stringify(rects);
      if (key !== this._lastHit) { this._lastHit = key; this.native('input', { rects }); }
    },

    /* formatting */
    bytes(b, d = 1) {
      if (b == null) return '';
      const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0;
      while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
      return (i ? b.toFixed(b < 10 ? d : (b < 100 ? 1 : 0)) : b) + ' ' + u[i];
    },
    locale() { return (this.settings && this.settings.language) === 'ur' ? 'ur-PK' : 'en-GB'; },
    /** Locale-aware date string. Accepts a Date, epoch seconds/ms, or nothing for now. */
    date(d, opts) {
      if (d == null) d = new Date();
      else if (!(d instanceof Date)) d = new Date(typeof d === 'number' && d < 1e12 ? d * 1000 : d);
      return d.toLocaleDateString(this.locale(), opts || { weekday: 'short', day: 'numeric', month: 'short' });
    },
    /** Locale-aware number formatting (grouping, digits). */
    num(n, opts) {
      const v = Number(n);
      if (!isFinite(v)) return String(n == null ? '' : n);
      try { return v.toLocaleString(this.locale(), opts || {}); } catch (e) { return String(v); }
    },
    /** First day of the week for the active locale: 0 = Sunday … 6 = Saturday. */
    weekStart() {
      try {
        const loc = new Intl.Locale(this.locale());
        const wi = loc.weekInfo || (loc.getWeekInfo && loc.getWeekInfo());
        if (wi && wi.firstDay) return wi.firstDay % 7;
      } catch (e) { }
      return this.lang() === 'ur' ? 0 : 1;
    },
    /** Short weekday names in locale order, starting at weekStart(). */
    weekdays(style) {
      const fmt = new Intl.DateTimeFormat(this.locale(), { weekday: style || 'short' });
      const start = this.weekStart(), out = [];
      // 2024-01-07 is a Sunday; walk from it so the order is locale-independent.
      for (let i = 0; i < 7; i++) out.push(fmt.format(new Date(2024, 0, 7 + ((start + i) % 7))));
      return out;
    },
    rel(t) {
      const s = (Date.now() / 1000) - t;
      if (s < 60) return this.tr('common.now', 'now');
      if (s < 3600) return this.tr('common.min_ago', '{n} min ago', { n: Math.floor(s / 60) });
      if (s < 86400) return this.tr('common.h_ago', '{n} h ago', { n: Math.floor(s / 3600) });
      return new Date(t * 1000).toLocaleDateString(this.locale(), { day: 'numeric', month: 'short' });
    },
    time(d, sec) {
      d = d || new Date();
      const h24 = !this.settings || this.settings.clock24 !== false;
      return d.toLocaleTimeString(this.locale(), { hour: '2-digit', minute: '2-digit', second: sec ? '2-digit' : undefined, hour12: !h24 });
    },
    esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); },
    debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; },

    /* context menu */
    menuScreenOffset() {
      const g = L.geom || {};
      const t = document.title;
      if (t === 'Dock') return [g.x || 0, (g.y || 0) + ((g.h || screen.height) - innerHeight)];
      if (t === 'Desktop' || t === 'Top bar') return [g.x || 0, g.y || 0];
      if (t === 'Overlay') return [0, 0];
      return null;
    },
    menuGlass(m, x, y) {
      const off = L.menuScreenOffset();
      if (!off || !m) return;
      m.classList.add('glass');
      m.style.setProperty('--gx', ((x == null ? m.offsetLeft : x) + off[0]) + 'px');
      m.style.setProperty('--gy', ((y == null ? m.offsetTop : y) + off[1]) + 'px');
    },
    menu(x, y, items, onClose) {
      L.closeMenu();
      L._menuPrev = document.activeElement;
      const m = document.createElement('div');
      m.className = 'menu';
      m.setAttribute('role', 'menu');
      items.forEach(it => {
        if (it === '-') { m.insertAdjacentHTML('beforeend', '<div class="sep"></div>'); return; }
        const d = document.createElement('div');
        d.className = 'mi' + (it.danger ? ' danger' : '') + (it.disabled ? ' dis' : '');
        d.setAttribute('role', 'menuitem');
        d.tabIndex = -1;
        d.innerHTML = (it.img ? `<img class="mi-img" src="${L.esc(it.img)}" alt="" onerror="Lumina.imgFail(this,'/ui/img/apps/launchpad.svg')">` : it.icon ? icon(it.icon) : '<span style="width:15px"></span>') + `<span>${L.bdi(it.label)}</span>` + (it.kbd ? `<kbd>${it.kbd}</kbd>` : '');
        d.onclick = (e) => { e.stopPropagation(); L.closeMenu(); it.action && it.action(); };
        m.appendChild(d);
      });
      document.body.appendChild(m);
      // offsetWidth/Height: layout size, unaffected by the open animation
      const r = { width: m.offsetWidth, height: m.offsetHeight };
      let flipX = false, flipY = false;
      if (x + r.width > innerWidth - 6) { x = Math.max(6, x - r.width); flipX = true; }
      if (y + r.height > innerHeight - 6) { y = Math.max(6, y - r.height); flipY = true; }
      // Grow from the click point: the corner nearest the pointer is the origin.
      m.style.transformOrigin = (flipY ? 'bottom' : 'top') + ' ' + (flipX ? 'right' : 'left');
      m.style.left = x + 'px'; m.style.top = y + 'px';
      L.menuGlass(m, x, y);
      L._menu = m; L._menuClose = onClose;
      // Keyboard path: arrows move, Enter activates, Esc closes.
      const focusables = () => [...m.querySelectorAll('.mi:not(.dis)')];
      const focusAt = (i) => {
        const list = focusables(); if (!list.length) return;
        const el = list[(i + list.length) % list.length];
        if (el && typeof el.focus === 'function') el.focus();
      };
      m.addEventListener('keydown', (e) => {
        const list = focusables();
        const at = list.indexOf(document.activeElement);
        if (e.key === 'ArrowDown') { e.preventDefault(); focusAt(at + 1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); focusAt(at < 0 ? list.length - 1 : at - 1); }
        else if (e.key === 'Home') { e.preventDefault(); focusAt(0); }
        else if (e.key === 'End') { e.preventDefault(); focusAt(list.length - 1); }
        else if (e.key === 'Enter' || e.key === ' ') {
          const el = document.activeElement;
          if (el && el.classList && el.classList.contains('mi')) { e.preventDefault(); el.click(); }
        } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); L.closeMenu(); }
      });
      setTimeout(() => { if (L._menu === m) focusAt(0); }, 0);
      setTimeout(() => document.addEventListener('mousedown', L._menuOut = (e) => { if (!m.contains(e.target)) L.closeMenu(); }), 0);
      return m;
    },
    closeMenu() {
      const m = L._menu;
      if (!m) return;
      L._menu = null;
      document.removeEventListener('mousedown', L._menuOut);
      // fade before detaching; .out already drops pointer events
      m.classList.add('out');
      setTimeout(() => m.remove(), 150);
      const prev = L._menuPrev; L._menuPrev = null;
      if (prev && typeof prev.focus === 'function') { try { prev.focus(); } catch (e) { } }
      L._menuClose && L._menuClose();
    },

    /* modal dialog inside the current page */
    dialog({ title, text, buttons, input, value, parent, index }) {
      return new Promise(res => {
        const bg = document.createElement('div');
        bg.className = 'modal-bg';
        const titleId = 'dlg-title-' + (++dialogSeq);
        bg.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="${titleId}"><h3 id="${titleId}">${L.esc(title || '')}</h3>${text ? `<p>${L.esc(text)}</p>` : ''}
          ${input ? `<input class="input" dir="auto" style="width:100%" value="${L.esc(value || '')}" type="${input === 'password' ? 'password' : 'text'}" aria-label="${L.esc(title || '')}">` : ''}
          <div class="acts"></div></div>`;
        const acts = bg.querySelector('.acts');
        const inp = bg.querySelector('input');
        const prevFocus = document.activeElement;
        let done = false;
        /* Resolve once.  A second Escape / a click on a button after the
           dialog started fading out must not resolve the promise twice. */
        function close(v) {
          if (done) return;
          done = true;
          document.removeEventListener('keydown', onKey, true);
          bg.classList.add('out');
          setTimeout(() => bg.remove(), 160);
          if (prevFocus && typeof prevFocus.focus === 'function') { try { prevFocus.focus(); } catch (e) { } }
          res(v);
        }
        function pick(i) { close(i === 0 ? (inp ? inp.value : true) : (index ? i : null)); }
        /* Let callers dismiss a dialog they opened on a timer without touching
           the DOM directly (which would leave the key listener behind). */
        bg.close = close;
        (buttons || [this.tr('ok', 'OK')]).forEach((b, i) => {
          const btn = document.createElement('button');
          btn.className = 'btn' + (i === 0 ? ' primary' : '');
          btn.textContent = b;
          btn.onclick = () => pick(i);
          acts.appendChild(btn);
        });
        /* Enter confirms, Escape cancels, Tab stays inside the dialog — for
           every dialog, not only the ones with a text field.  Capture phase
           so a page-level key handler cannot swallow the key before the
           dialog sees it. */
        function onKey(e) {
          if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(null); return; }
          if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); pick(0); return; }
          if (e.key === 'Tab') {
            const f = [...bg.querySelectorAll('button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])')].filter(x => !x.disabled && x.offsetParent !== null);
            if (!f.length) return;
            const first = f[0], last = f[f.length - 1];
            if (e.shiftKey && (document.activeElement === first || !bg.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
            else if (!e.shiftKey && (document.activeElement === last || !bg.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
          }
        }
        (parent || document.querySelector('.win-body') || document.body).appendChild(bg);
        document.addEventListener('keydown', onKey, true);
        if (inp) { inp.focus(); inp.select(); }
        else { const b0 = acts.querySelector('.btn.primary'); b0 && b0.focus(); }
      });
    },
    ripple(el, e) {
      if (this.motion) this.motion.ripple(el, e);
    },

    /* keyboard shortcut hints: show a small overlay with the real bindings
       from system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml */
    shortcuts() {
      if (document.querySelector('.shortcuts')) return;
      const d = document.createElement('div');
      d.className = 'shortcuts';
      d.setAttribute('role', 'dialog');
      d.setAttribute('aria-modal', 'true');
      d.setAttribute('aria-label', this.tr('sc.title', 'Keyboard shortcuts'));
      const rows = [
        [['Super'], ['sc.start', 'Start menu']],
        [['Super', 'A'], ['sc.cc', 'Control Centre']],
        [['Super', 'G'], ['sc.launchpad', 'Launchpad']],
        [['Super', 'S'], ['sc.search', 'Search']],
        [['Super', 'Space'], ['sc.search', 'Search']],
        [['Super', 'Tab'], ['sc.taskview', 'Task view']],
        [['Super', 'E'], ['sc.files', 'File Explorer']],
        [['Super', 'I'], ['sc.settings', 'Settings']],
        [['Super', 'N'], ['sc.notifications', 'Notifications']],
        [['Super', 'P'], ['sc.perf', 'Performance overlay']],
        [['Super', 'L'], ['sc.lock', 'Lock screen']],
        [['Super', 'D'], ['sc.show_desktop', 'Show desktop']],
        [['Super', '1…4'], ['sc.switch_ws', 'Switch workspace']],
        [['Ctrl', 'Super', '← / →'], ['sc.prev_next_ws', 'Previous / next workspace']],
        [['Ctrl', 'K'], ['sc.cmd', 'Command palette']],
        [['Ctrl', '/'], ['sc.shortcuts', 'Keyboard shortcuts']],
        [['Ctrl', 'Alt', 'T'], ['sc.terminal', 'Terminal']],
        [['Ctrl', 'Shift', 'Esc'], ['sc.taskmgr', 'Task Manager']],
        [['Ctrl', 'Alt', 'Delete'], ['sc.power', 'Power menu']],
        [['Print'], ['sc.snip_region', 'Snip a region']],
        [['Super', 'Shift', 'S'], ['sc.snip_region', 'Snip a region']],
        [['Shift', 'Print'], ['sc.snip_full', 'Snip full screen']],
        [['Alt', 'Tab'], ['sc.switch_win', 'Switch windows']],
        [['Alt', 'F4'], ['sc.close_win', 'Close window']],
        [['Super', '↑ / ↓'], ['sc.max_min', 'Maximise / minimise window']],
        [['Super', '← / →'], ['sc.tile', 'Tile window left / right']],
        [['Esc'], ['sc.esc', 'Close menus and dialogs']],
      ];
      d.innerHTML = `
        <div class="sc-panel">
          <h3>${L.esc(this.tr('sc.title', 'Keyboard shortcuts'))}</h3>
          <table>
            ${rows.map(([keys, label]) => `<tr><td>${keys.map(k => `<kbd>${L.esc(k)}</kbd>`).join(' + ')}</td><td>${L.esc(this.tr(label[0], label[1]))}</td></tr>`).join('')}
          </table>
          <button class="btn primary" type="button">${L.esc(this.tr('sc.got_it', 'Got it'))}</button>
        </div>`;
      const prevFocus = document.activeElement;
      const close = () => {
        if (!d.parentNode) return;
        d.classList.remove('on');
        document.removeEventListener('keydown', onKey, true);
        setTimeout(() => d.remove(), 220);
        if (prevFocus && typeof prevFocus.focus === 'function') { try { prevFocus.focus(); } catch (e) { } }
      };
      const onKey = (e) => {
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
        else if (e.key === 'Tab') { e.preventDefault(); const b = d.querySelector('button'); if (b && b.focus) b.focus(); }
      };
      d.addEventListener('mousedown', (e) => { if (e.target === d) close(); });
      d.querySelector('button').onclick = close;
      document.addEventListener('keydown', onKey, true);
      document.body.appendChild(d);
      setTimeout(() => d.classList.add('on'), 10);
      const btn = d.querySelector('button'); if (btn && btn.focus) btn.focus();
    },
  };

  /* =====================================================================
     LuminaOS motion layer (Aurora) — docs/MOTION-SYSTEM.md
     Springs, tracked WAAPI, FLIP, origin-aware transforms, capped stagger
     and reduced-motion gating.  Everything degrades to an immediate state
     change when motion is Subtle/Off or the OS asks for reduced motion.
     ===================================================================== */
  const SPRINGS = {
    pop: { stiffness: 520, damping: 30, mass: 1 },
    soft: { stiffness: 300, damping: 28, mass: 1 },
    snap: { stiffness: 640, damping: 44, mass: 1 },
    gentle: { stiffness: 220, damping: 26, mass: 1 },
  };
  const springCache = {};
  function springCfg(preset) {
    if (preset && typeof preset === 'object') {
      const base = typeof preset.preset === 'string' ? (SPRINGS[preset.preset] || SPRINGS.pop) : SPRINGS.pop;
      return Object.assign({}, base, preset);
    }
    return SPRINGS[preset] || SPRINGS.pop;
  }
  function springSamples(preset, opts) {
    const c = springCfg(preset), o = opts || {};
    const k = c.stiffness, d = c.damping, m = c.mass || 1;
    const restDelta = o.restDelta == null ? 0.002 : o.restDelta;
    const restSpeed = o.restSpeed == null ? 0.02 : o.restSpeed;
    const maxMs = o.maxMs || 900;
    const dt = 1 / 240;
    let x = 0, v = Number(o.velocity) || 0, t = 0, lastSample = 0;
    const values = [0];
    while (t < maxMs / 1000) {
      const a = (-k * (x - 1) - d * v) / m;
      v += a * dt; x += v * dt; t += dt;
      if (t - lastSample >= 1 / 60) { values.push(x); lastSample = t; }
      if (Math.abs(x - 1) < restDelta && Math.abs(v) < restSpeed) break;
    }
    values.push(1);
    return { duration: Math.max(120, Math.round(t * 1000)), values };
  }
  function springEasing(preset, opts) {
    const key = (typeof preset === 'string' ? preset : JSON.stringify(preset)) + '|' + JSON.stringify(opts || {});
    if (springCache[key]) return springCache[key];
    const s = springSamples(preset, opts);
    const css = 'linear(' + s.values.map(v => String(Math.round(v * 1000) / 1000)).join(', ') + ')';
    springCache[key] = { css, duration: s.duration };
    return springCache[key];
  }
  const motion = {
    springs: SPRINGS,
    _anims: new Set(),
    _springs: new Set(),
    _lastLevel: null,
    level() { return L.motionLevel(); },
    osReduced() {
      try { return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; }
    },
    on() { return this.level() === 'full' && !this.osReduced(); },
    duration(ms) {
      const lv = this.level();
      if (lv === 'off' || this.osReduced()) return 0;
      if (lv === 'subtle') return Math.min(ms, 120);
      return ms;
    },
    stagger(i, step, cap) { return Math.min(Math.max(0, i | 0), cap == null ? 6 : cap) * (step == null ? 24 : step); },
    springEasing(preset, opts) { return springEasing(preset, opts); },
    _track(a) {
      if (!a) return a;
      this._anims.add(a);
      const drop = () => this._anims.delete(a);
      try { if (a.finished && a.finished.then) a.finished.then(drop, drop); } catch (e) { drop(); }
      return a;
    },
    play(el, frames, opts) {
      if (!el || typeof el.animate !== 'function') return null;
      const o = Object.assign({}, opts || {});
      const force = !!o.force; delete o.force;
      if (!force && !this.on()) return null;
      let dur = o.duration == null ? 240 : o.duration;
      if (o.easing && typeof o.easing === 'object') {
        const se = springEasing(o.easing.preset || o.easing, o.easing);
        o.easing = se.css;
        if (o.duration == null) dur = se.duration;
      }
      dur = force ? dur : this.duration(dur);
      if (dur <= 0) return null;
      o.duration = dur;
      let a;
      try { a = el.animate(frames, o); } catch (e) { return null; }
      return this._track(a);
    },
    cancel(el) {
      this._anims.forEach(a => {
        try { if (!el || (a.effect && a.effect.target === el)) a.cancel(); } catch (e) { }
      });
    },
    cancelAll() {
      this._anims.forEach(a => { try { a.cancel(); } catch (e) { } });
      this._anims.clear();
      this._springs.forEach(h => { try { h.cancel(); } catch (e) { } });
      this._springs.clear();
    },
    spring(opts) {
      const o = opts || {};
      const from = Number(o.from) || 0, to = o.to == null ? 1 : Number(o.to);
      const cfg = springCfg(o.preset || o);
      const k = cfg.stiffness, d = cfg.damping, m = cfg.mass || 1;
      const restDelta = o.restDelta == null ? 0.001 : o.restDelta;
      const restSpeed = o.restSpeed == null ? 0.02 : o.restSpeed;
      let x = from, v = Number(o.velocity) || 0, raf = null, done = false, last = 0;
      const handle = {
        cancel() { if (done) return; done = true; if (raf != null) cancelAnimationFrame(raf); motion._springs.delete(handle); if (o.onCancel) o.onCancel(); },
        finish() { if (done) return; done = true; if (raf != null) cancelAnimationFrame(raf); motion._springs.delete(handle); if (o.onUpdate) o.onUpdate(to, 0); if (o.onComplete) o.onComplete(); },
      };
      if (!this.on()) {
        if (o.onUpdate) o.onUpdate(to, 0);
        if (o.onComplete) o.onComplete();
        return handle;
      }
      const now = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
      const step = (ts) => {
        if (done) return;
        const t = typeof ts === 'number' ? ts : now();
        if (!last) last = t;
        let dt = Math.min(0.05, Math.max(0, (t - last) / 1000)); last = t;
        while (dt > 0) {
          const h = Math.min(dt, 1 / 240);
          const a = (-k * (x - to) - d * v) / m;
          v += a * h; x += v * h; dt -= h;
        }
        if (o.onUpdate) o.onUpdate(x, v);
        if (Math.abs(x - to) < restDelta && Math.abs(v) < restSpeed) {
          done = true; motion._springs.delete(handle);
          if (o.onUpdate) o.onUpdate(to, 0);
          if (o.onComplete) o.onComplete();
          return;
        }
        raf = requestAnimationFrame(step);
      };
      this._springs.add(handle);
      raf = requestAnimationFrame(step);
      return handle;
    },
    springTransform(el, opts) {
      const o = opts || {};
      const from = Object.assign({ x: 0, y: 0, scale: 1 }, o.from || {});
      const to = Object.assign({ x: 0, y: 0, scale: 1 }, o.to || {});
      const vel = o.velocity || {};
      const cur = { x: from.x, y: from.y, scale: from.scale };
      const write = () => {
        if (!el) return;
        const rest = Math.abs(cur.x) < 0.02 && Math.abs(cur.y) < 0.02 && Math.abs(cur.scale - 1) < 0.001;
        el.style.transform = rest ? '' : `translate(${cur.x.toFixed(2)}px, ${cur.y.toFixed(2)}px) scale(${cur.scale.toFixed(4)})`;
      };
      if (!this.on()) { if (el) el.style.transform = ''; if (o.onComplete) o.onComplete(); return { cancel() { }, finish() { } }; }
      const handles = [];
      let pending = 3;
      const done = () => { if (--pending === 0) { if (el) el.style.transform = ''; if (o.onComplete) o.onComplete(); } };
      const mk = (key, f, t, v) => this.spring({
        from: f, to: t, velocity: v, preset: o.preset || 'snap',
        onUpdate: (val) => { cur[key] = val; write(); },
        onComplete: done,
      });
      handles.push(mk('x', from.x, to.x, vel.x || 0));
      handles.push(mk('y', from.y, to.y, vel.y || 0));
      handles.push(mk('scale', from.scale, to.scale, 0));
      return { cancel() { handles.forEach(h => h.cancel()); if (el) el.style.transform = ''; }, finish() { handles.forEach(h => h.finish()); } };
    },
    capture(els) {
      const m = new Map();
      (els || []).forEach(el => { if (el && el.getBoundingClientRect) m.set(el, el.getBoundingClientRect()); });
      return m;
    },
    flip(els, before, opts) {
      if (!this.on()) return;
      const o = opts || {};
      (els || []).forEach((el, i) => {
        const b = before && before.get ? before.get(el) : null;
        if (!b || !el.getBoundingClientRect) return;
        const a = el.getBoundingClientRect();
        const dx = b.left - a.left, dy = b.top - a.top;
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
        this.play(el, [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], {
          duration: o.duration || 220, easing: o.easing || 'cubic-bezier(.2,.8,.2,1)',
          delay: o.stagger ? this.stagger(i, o.stagger, o.cap) : 0,
        });
      });
    },
    flipList(container, mutate, opts) {
      const o = opts || {};
      const key = o.key || (el => el.dataset && (el.dataset.id != null ? el.dataset.id : el.dataset.key));
      const before = new Map();
      if (container) [...container.children].forEach(el => { const k = key(el); if (k != null) before.set(String(k), el.getBoundingClientRect()); });
      if (mutate) mutate();
      if (!container || !this.on()) return;
      [...container.children].forEach(el => {
        const k = key(el); if (k == null) return;
        const b = before.get(String(k)); if (!b) return;
        const a = el.getBoundingClientRect();
        const dx = b.left - a.left, dy = b.top - a.top;
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
        this.play(el, [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], { duration: o.duration || 220, easing: o.easing || 'cubic-bezier(.2,.8,.2,1)' });
      });
    },
    origin(el, x, y, opts) {
      if (!el || !el.getBoundingClientRect) return;
      const r = el.getBoundingClientRect();
      const o = opts || {};
      const min = o.min == null ? 0 : o.min, max = o.max == null ? 100 : o.max;
      const clamp = (v) => Math.max(min, Math.min(max, v));
      const ox = r.width ? clamp((x - r.left) / r.width * 100) : 50;
      const oy = r.height ? clamp((y - r.top) / r.height * 100) : 50;
      el.style.transformOrigin = `${ox.toFixed(1)}% ${oy.toFixed(1)}%`;
    },
    ripple(el, e) {
      if (!el || !this.on()) return;
      const r = el.getBoundingClientRect(); const s = Math.max(r.width, r.height) * 1.1;
      const d = document.createElement('i'); d.className = 'ripple';
      el.classList.add('rip');
      const cx = e && e.clientX != null ? e.clientX - r.left : r.width / 2;
      const cy = e && e.clientY != null ? e.clientY - r.top : r.height / 2;
      d.style.cssText = `width:${s}px;height:${s}px;left:${cx - s / 2}px;top:${cy - s / 2}px`;
      el.appendChild(d); setTimeout(() => d.remove(), 560);
    },
    sync() {
      const lv = this.level();
      if (this._lastLevel !== null && this._lastLevel !== lv && lv !== 'full') this.cancelAll();
      this._lastLevel = lv;
    },
  };
  L.motion = motion;
  try {
    if (typeof matchMedia === 'function') {
      const mq = matchMedia('(prefers-reduced-motion: reduce)');
      const onChange = () => { try { L.motion.cancelAll(); } catch (e) { } };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  } catch (e) { }

  /* Global keyboard shortcuts (work in every shell page).
     Ctrl+K opens the command palette (xfce4-keyboard-shortcuts.xml binds
     <Primary>k to `lumina-ctl command`); Ctrl+/ shows this shortcut sheet.
     Super+D, Super+L and Super+Tab are WM/command grabs; the page handlers
     below are only fallbacks for when the grab does not fire. */
  (function () {
    let ignoring = false;
    document.addEventListener('keydown', e => {
      if (ignoring || e.repeat) return;
      const s = e.metaKey || e.ctrlKey;
      if (e.key === 'Escape') { L.closeMenu(); return; }
      if (s && e.key.toLowerCase() === 'k') { e.preventDefault(); L.ui('command'); return; }
      if (s && e.key === '/') { e.preventDefault(); L.shortcuts(); return; }
      if (e.metaKey && e.key.toLowerCase() === 'l') { e.preventDefault(); L.post('/api/power', { action: 'lock' }).then(r => { if (!r || !r.ok) L.notify(L.tr('power.lock_failed', 'Could not lock the screen'), (r && r.error) || L.tr('power.no_locker', 'No trusted session locker is available.'), 'lock', 'LuminaOS'); }).catch(() => { L.notify(L.tr('power.lock_failed', 'Could not lock the screen'), L.tr('power.locker_no_response', 'The session locker did not respond.'), 'lock', 'LuminaOS'); }); return; }
      if (e.metaKey && e.key === 'Tab') { e.preventDefault(); L.ui('taskview'); return; }
    });
  })();
  document.addEventListener('keydown', e => { if (e.key === 'Escape') L.closeMenu(); });

  /* Premium press feedback: a short ripple on shell buttons and tiles. */
  document.addEventListener('pointerdown', e => {
    if (!L.motionOn || !L.motionOn()) return;
    const el = e.target && e.target.closest && e.target.closest('.btn, .icon-btn, .tb, .tile, .gi, .lpi, .nav, .row.click, .pill, .chip, .dchip, .tab, .it, .ri2, .pb');
    if (!el || el.disabled || el.classList.contains('dis')) return;
    if (el.closest('.switch, input, select, textarea, .slider')) return;
    L.ripple(el, e);
  }, { passive: true });

  /* Keyboard accessibility: expose common clickable surfaces to Tab and
     activate them with Enter or Space. Native controls keep their own behavior. */
  const KEY_CLASSES = ['nav', 'tile', 'opt', 'swatch', 'wall', 'gi', 'pitem', 'it', 'di', 'ai', 'tab', 'lpi', 'ri2', 'tw', 'pb', 'tvd', 'q', 'switch-item',
    'row', 'click', 'r', 'ac', 'chip', 'crumb', 'nitem', 'x', 'pill', 'user', 'dchip', 'theme', 'preset', 'hi'];
  const ROVING_GROUPS = '[role="tablist"], .tabs, #nav, #rail, .grid, #strip, .applist';
  const EXTRA_CONTROLS = [
    ['.tab .tx', el => L.tr('a11y.close_tab', 'Close tab')],
    ['.hdots i', el => L.tr('a11y.slide_n', 'Slide {n}', { n: Number(el.dataset.k) + 1 })],
    ['#strip img', el => L.tr('a11y.photo_n', 'Photo {n}', { n: Number(el.dataset.k) + 1 })],
    ['#gal [data-g]', el => el.dataset.g === 'm' ? L.tr('a11y.open_photo_n', 'Open photo {n}', { n: Number(el.dataset.i) + 1 }) : L.tr('a11y.open_wallpaper_n', 'Open wallpaper {n}', { n: Number(el.dataset.i) + 1 })],
    ['.sw div[data-a]', el => L.tr('a11y.accent_colour_n', 'Accent colour {name}', { name: el.dataset.a })],
    ['.walls img[data-n]', el => L.tr('a11y.wallpaper_n', 'Wallpaper {name}', { name: String(el.dataset.n || '').replace(/\.[a-z0-9]+$/i, '') })],
    ['#addr', () => L.tr('a11y.edit_location', 'Edit location')],
    ['#saddr', () => L.tr('a11y.edit_location', 'Edit location')],
    ['th[data-k]', el => L.tr('a11y.sort_by', 'Sort by {name}', { name: (el.textContent || '').replace(/[↑↓]/g, '').trim() })],
  ];
  function autoLabel(el, cls) {
    if (cls === 'nav' && !(el.textContent || '').trim()) return el.getAttribute('title') || L.tr('a11y.toggle_navigation', 'Toggle navigation');
    if (cls === 'swatch' && el.dataset.a) return L.tr('a11y.accent_colour_n', 'Accent colour {name}', { name: el.dataset.a });
    if (cls === 'wall') {
      const im = el.querySelector('img'); const n = el.dataset.n || (im && (im.alt || im.dataset.n)) || '';
      return n ? L.tr('a11y.wallpaper_n', 'Wallpaper {name}', { name: String(n).replace(/\.[a-z0-9]+$/i, '') }) : '';
    }
    if (cls === 'theme' && el.dataset.t) return el.dataset.t === 'light' ? L.tr('settings.light_theme', 'Light theme') : L.tr('settings.dark_theme', 'Dark theme');
    if (['opt', 'gi', 'tile', 'pitem', 'it', 'di', 'ai', 'lpi', 'ri2', 'q', 'dchip', 'preset'].indexOf(cls) >= 0) {
      const t = (el.textContent || '').trim();
      return t ? t.slice(0, 80) : '';
    }
    return '';
  }
  function controlLabel(el, cls) {
    if (el.getAttribute('aria-label')) return;
    const label = autoLabel(el, cls);
    if (label) { el.setAttribute('aria-label', label); el.setAttribute('data-auto-label', '1'); }
  }
  function refreshAutoLabels(root) {
    if (!root || !root.querySelectorAll) return;
    KEY_CLASSES.forEach(cls => {
      root.querySelectorAll('.' + cls + '[data-auto-label]').forEach(el => {
        const label = autoLabel(el, cls);
        if (label) el.setAttribute('aria-label', label);
      });
    });
    EXTRA_CONTROLS.forEach(([sel, label]) => {
      root.querySelectorAll(sel + '[data-auto-label]').forEach(el => { el.setAttribute('aria-label', label(el)); });
    });
    root.querySelectorAll('.slide[data-id][data-auto-label]').forEach(el => {
      const h = el.querySelector('h1');
      el.setAttribute('aria-label', L.tr('a11y.featured', 'Featured: {name}', { name: h ? h.textContent.trim() : L.tr('common.app', 'App') }));
    });
    root.querySelectorAll('tr[data-pid][data-auto-label], tr[data-n][data-auto-label]').forEach(el => {
      el.setAttribute('aria-label', L.tr('a11y.select_row', 'Select {name}', { name: (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 60) }));
    });
  }
  function syncState(el) {
    const role = el.getAttribute('role');
    const on = el.classList.contains('on') || el.classList.contains('cur') || el.classList.contains('active');
    if (role === 'tab') el.setAttribute('aria-selected', on ? 'true' : 'false');
    else if (role === 'button' && el.matches('.swatch,.wall,.theme,.opt,.tile,.gi,.pitem,.it,.di,.ai,.lpi,.ri2,.q,.dchip,.preset,.chip')) el.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (el.matches('tr[data-pid], tr[data-n]')) el.setAttribute('aria-selected', el.classList.contains('sel') ? 'true' : 'false');
    if (el.classList.contains('nav') || el.classList.contains('r')) { if (on) el.setAttribute('aria-current', 'page'); else el.removeAttribute('aria-current'); }
  }
  function syncRoving(group) {
    const items = Array.from(group.querySelectorAll('[data-roving]')).filter(x => x.offsetParent !== null);
    if (!items.length) return;
    let active = items.find(x => x.classList.contains('on') || x.classList.contains('cur') || x.classList.contains('active') || x.getAttribute('aria-selected') === 'true' || x.getAttribute('aria-current'));
    if (!active) active = items[0];
    items.forEach(x => x.setAttribute('tabindex', x === active ? '0' : '-1'));
  }
  function enhanceKeyboard(root) {
    if (!root || !root.querySelectorAll) return;
    KEY_CLASSES.forEach(cls => {
      root.querySelectorAll('.' + cls).forEach(el => {
        const native = ['INPUT', 'BUTTON', 'SELECT', 'TEXTAREA', 'A'].indexOf(el.tagName) >= 0;
        if (native || !el.setAttribute || el.hasAttribute('tabindex')) return;
        // Static status pills and non-clickable info rows are not controls.
        if (cls === 'pill' && typeof el.onclick !== 'function') return;
        if (cls === 'row' && !el.classList.contains('click') && typeof el.onclick !== 'function') return;
        el.setAttribute('tabindex', '0');
        if (!el.hasAttribute('role')) el.setAttribute('role', cls === 'tab' ? 'tab' : 'button');
        controlLabel(el, cls);
        syncState(el);
        if (el.closest(ROVING_GROUPS)) el.setAttribute('data-roving', '1');
      });
    });
    EXTRA_CONTROLS.forEach(([sel, label]) => {
      root.querySelectorAll(sel).forEach(el => {
        if (el.hasAttribute('tabindex') || el.hasAttribute('data-kbd')) return;
        el.setAttribute('data-kbd', '1');
        el.setAttribute('tabindex', '0');
        if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
        if (!el.getAttribute('aria-label')) { el.setAttribute('aria-label', label(el)); el.setAttribute('data-auto-label', '1'); }
        if (el.closest(ROVING_GROUPS)) el.setAttribute('data-roving', '1');
      });
    });
    root.querySelectorAll('.slide[data-id]').forEach(el => {
      if (el.hasAttribute('tabindex')) return;
      el.setAttribute('tabindex', '0');
      el.setAttribute('role', 'group');
      const h = el.querySelector('h1');
      if (!el.getAttribute('aria-label')) { el.setAttribute('aria-label', L.tr('a11y.featured', 'Featured: {name}', { name: h ? h.textContent.trim() : L.tr('common.app', 'App') })); el.setAttribute('data-auto-label', '1'); }
      el.onkeydown = e => { if (e.target === el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); el.click(); } };
    });
    root.querySelectorAll('tr[data-pid], tr[data-n]').forEach(el => {
      if (el.hasAttribute('tabindex')) return;
      el.setAttribute('tabindex', '0');
      el.setAttribute('aria-selected', el.classList.contains('sel') ? 'true' : 'false');
      if (!el.getAttribute('aria-label')) { el.setAttribute('aria-label', L.tr('a11y.select_row', 'Select {name}', { name: (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 60) })); el.setAttribute('data-auto-label', '1'); }
      el.onkeydown = e => { if (e.target === el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); el.click(); } };
    });
    document.querySelectorAll(ROVING_GROUPS).forEach(syncRoving);
  }
  function arrowNav(e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const el = document.activeElement;
    if (!el || !el.closest || el.matches('input,textarea,select,[contenteditable]')) return;
    const group = el.closest(ROVING_GROUPS);
    if (!group) return;
    const items = Array.from(group.querySelectorAll('[data-roving]')).filter(x => x.offsetParent !== null);
    const idx = items.indexOf(el);
    if (idx < 0) return;
    let next = idx;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = idx + 1;
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = idx - 1;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = items.length - 1;
    else return;
    if (next < 0 || next >= items.length) return;
    e.preventDefault();
    items[next].focus();
    if (group.matches('.tabs, [role="tablist"]')) {
      const t = items[next];
      if (typeof t.onclick === 'function') t.click();
      else if (typeof t.onmousedown === 'function') t.onmousedown({ button: 0, target: t, preventDefault() {}, stopPropagation() {} });
    }
  }
  function addSkipLink() {
    if (document.querySelector('.skip-link')) return;
    // App windows wrap their content in #win; shell chrome has no main region.
    if (!document.querySelector('#win')) return;
    const sels = ['#main', '#pane', '#ct', '.main', 'main', '.content', '.body', '.chat', '.c', '#stage', '.gal', '#ed', '.col', '.wrap'];
    let main = null;
    for (const s of sels) { main = document.querySelector(s); if (main) break; }
    if (!main) return;
    if (!main.id) main.id = 'main';
    const nativeFocus = ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].indexOf(main.tagName) >= 0;
    if (!nativeFocus && !main.hasAttribute('tabindex')) main.setAttribute('tabindex', '-1');
    const a = document.createElement('a');
    a.className = 'skip-link';
    a.href = '#' + main.id;
    a.setAttribute('data-i18n', 'a11y.skip_to_main');
    a.textContent = L.tr('a11y.skip_to_main', 'Skip to main content');
    a.addEventListener('click', e => { e.preventDefault(); main.focus(); if (main.scrollIntoView) main.scrollIntoView({ block: 'start' }); });
    document.body.insertBefore(a, document.body.firstChild);
  }
  function initKeyboardNav() {
    addSkipLink();
    enhanceKeyboard(document);
    document.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') {
        const el = document.activeElement;
        if (!el || ['INPUT', 'BUTTON', 'SELECT', 'TEXTAREA', 'A'].indexOf(el.tagName) >= 0) return;
        const role = el.getAttribute && el.getAttribute('role');
        if (role !== 'button' && role !== 'tab') return;
        e.preventDefault();
        if (typeof el.onclick === 'function') el.click();
        else if (e.key === 'Enter' && typeof el.ondblclick === 'function') el.ondblclick(e);
        else if (typeof el.onmousedown === 'function') el.onmousedown(e);
        else if (typeof el.ondblclick === 'function') el.ondblclick(e);
        else if (typeof el.click === 'function') el.click();
        return;
      }
      arrowNav(e);
    });
    document.addEventListener('focusin', e => {
      const el = e.target;
      if (!el || !el.hasAttribute || !el.hasAttribute('data-roving')) return;
      const group = el.closest(ROVING_GROUPS);
      if (!group) return;
      group.querySelectorAll('[data-roving]').forEach(x => x.setAttribute('tabindex', x === el ? '0' : '-1'));
    });
    document.addEventListener('click', e => {
      const el = e.target && e.target.closest && e.target.closest('[role="button"], [role="tab"], .nav, tr[data-pid], tr[data-n]');
      if (!el) return;
      setTimeout(() => {
        const group = el.closest(ROVING_GROUPS);
        if (group) { group.querySelectorAll('[data-roving]').forEach(syncState); syncRoving(group); }
        syncState(el);
      }, 0);
    }, true);
    if (typeof MutationObserver !== 'undefined' && document.body) {
      let pending = null;
      new MutationObserver(() => {
        if (pending) clearTimeout(pending);
        pending = setTimeout(() => { pending = null; enhanceKeyboard(document.body); }, 80);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initKeyboardNav);
  else initKeyboardNav();
})();
/* forward page errors to the host log */
window.addEventListener('error', e => { try { window.webkit.messageHandlers.lumina.postMessage(JSON.stringify({ cmd: 'log', msg: 'JS error: ' + e.message + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno })); } catch (x) { } });
window.addEventListener('unhandledrejection', e => { try { window.webkit.messageHandlers.lumina.postMessage(JSON.stringify({ cmd: 'log', msg: 'Unhandled: ' + (e.reason && (e.reason.stack || e.reason.message) || e.reason) })); } catch (x) { } });
