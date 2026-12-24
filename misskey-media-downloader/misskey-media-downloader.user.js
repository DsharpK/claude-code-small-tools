// ==UserScript==
// @name         Misskey Media Downloader
// @name:ko      미스키 미디어 다운로더
// @name:ja      Misskey メディアダウンローダー
// @description  Download images/videos from Misskey notes with one click
// @description:ko 미스키 노트의 이미지/동영상을 원클릭으로 다운로드
// @namespace    https://greasyfork.org/
// @version      2026.11.30.02
// @author       Custom
// @match        https://misskey.io/*
// @grant        GM_download
// @grant        GM_setValue
// @grant        GM_getValue
// @grant        GM_registerMenuCommand
// @license      MIT
// ==/UserScript==

/* jshint esversion: 11 */

// ───────────────────────────────────────────────
// 파일명 패턴 설정
// 사용 가능한 태그:
//   {user-name}   유저 이름 (display name)
//   {user-id}     유저 ID (@뒤의 username)
//   {note-id}     노트 ID
//   {date}        날짜 (YYYYMMDD)
//   {index}       파일 순서 (여러 파일일 때 00, 01...)
//   {file-ext}    파일 확장자
// ───────────────────────────────────────────────
const DEFAULT_FILENAME = 'misskey_{user-id}_{note-id}_{index}'

// 서버가 판별한 MIME → 확장자 (URL에 확장자가 없는 리모트 파일용)
const MIME_EXT = {
    'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/avif': 'avif',
    'image/gif': 'gif', 'image/apng': 'png', 'image/bmp': 'bmp', 'image/svg+xml': 'svg',
    'video/mp4': 'mp4', 'video/webm': 'webm', 'video/quicktime': 'mov', 'video/x-matroska': 'mkv',
    'audio/mpeg': 'mp3', 'audio/ogg': 'ogg', 'audio/wav': 'wav', 'audio/flac': 'flac',
    'audio/aac': 'aac', 'audio/mp4': 'm4a', 'audio/webm': 'weba',
}

const MMD = (function () {
    let lang, history

    return {
        init: async function () {
            const htmlLang = document.documentElement.lang || ''
            lang = this.language[htmlLang] || this.language[htmlLang.split('-')[0]] || this.language.en
            history = await this.storage()

            GM_registerMenuCommand(lang.settings, () => this.openSettings())

            const style = document.createElement('style')
            style.textContent = this.css
            document.head.appendChild(style)

            // MutationObserver로 동적으로 추가되는 노트 감지
            // (노트 안쪽에 미디어가 나중에 추가되는 경우도 있으므로 상위 article도 다시 검사)
            const observer = new MutationObserver(mutations => {
                mutations.forEach(m => m.addedNodes.forEach(node => {
                    if (node.nodeType !== 1) return
                    if (node.closest?.('.mmd-btn')) return
                    this.detectNotes(node)
                }))
            })
            observer.observe(document.body, { childList: true, subtree: true })

            // 초기 로드된 노트들도 처리
            setTimeout(() => this.detectNotes(document.body), 1500)
        },

        detectNotes: function (root) {
            // Misskey 노트 article 탐색
            const articles = new Set(root.querySelectorAll('article'))
            const parent = root.closest?.('article')
            if (parent) articles.add(parent)
            articles.forEach(article => this.processArticle(article))
        },

        processArticle: function (article) {
            // Vue가 다시 그리면서 버튼이 사라진 경우를 대비해 버튼 존재 여부로 판단
            if (article.querySelector('.mmd-btn')) return

            // 버튼 삽입 위치: 노트 하단 액션 바(<footer>).
            //  misskey.io의 CSS 클래스명은 빌드마다 해시되므로 클래스가 아니라 태그로 찾는다.
            const footers = article.querySelectorAll('footer')
            const footer = footers[footers.length - 1]
            if (!footer) return

            // 노트 ID 추출: 헤더의 타임스탬프 링크에서
            const link = article.querySelector('header a[href*="/notes/"]') || article.querySelector('a[href*="/notes/"]')
            if (!link) return
            const noteId = link.href.split('/notes/').pop().split(/[/?#]/)[0]
            if (!noteId) return

            // 미디어가 있는 노트인지 확인
            //  (아바타/이모지 img는 제외. 가려진 민감 미디어는 img가 없으므로 아이콘으로 판별)
            const hasMedia = article.querySelector(
                'img[data-marker], video, audio, ' +
                // 동영상은 <video> 대신 썸네일 <img> + 재생 아이콘으로 그려짐
                //  (URL 미리보기의 재생 버튼은 button 안에 있으므로 div 3단 조건으로 제외)
                'div > div > div > .ti-player-play, ' +
                // 가려진 민감 미디어 / 데이터 절약 모드 자리표시
                '.ti-eye-exclamation, .ti-photo, .ti-movie, .ti-music, .ti-alert-triangle, ' +
                // 미리보기 불가 파일(배너형 다운로드 링크)
                'a[download]'
            )
            if (!hasMedia) return

            article.dataset.mmdNoteId = noteId

            const isExist = history.includes(noteId)

            const btn = document.createElement('button')
            btn.type = 'button'
            btn.className = 'mmd-btn ' + (isExist ? 'completed' : 'download')
            btn.innerHTML = this.svgIcon + '<span class="mmd-label">' + (isExist ? lang.completed : lang.download) + '</span>'
            btn.title = isExist ? lang.completed : lang.download

            footer.appendChild(btn)

            // Misskey 쪽 mousedown 핸들러(리노트/메뉴)가 반응하지 않도록 차단
            btn.addEventListener('mousedown', e => e.stopPropagation())
            btn.addEventListener('click', async e => {
                e.preventDefault()
                e.stopPropagation()
                if (btn.classList.contains('loading')) return
                // 클릭 시점에 dataset에서 noteId 재참조
                const id = article.dataset.mmdNoteId
                if (!id) { this.setStatus(btn, 'failed', 'noteId not found'); return }
                this.setStatus(btn, 'loading', lang.loading)
                await this.download(btn, id, isExist)
            })
        },

        // 로그인한 계정의 API 토큰 (Misskey 웹 클라이언트가 localStorage에 보관)
        //  misskey.io는 비로그인 API 요청에 대해 리모트 노트/로그인 필수 유저의 노트를 거부하므로
        //  (CONTENT_RESTRICTED_BY_SERVER / CONTENT_RESTRICTED_BY_USER) 토큰을 함께 보내야 한다.
        //  토큰은 같은 출처(misskey.io)의 API 호출에만 사용한다.
        getToken: function () {
            try {
                const account = JSON.parse(localStorage.getItem('account') || 'null')
                return (account && typeof account.token === 'string') ? account.token : null
            } catch (e) {
                return null
            }
        },

        callApi: async function (endpoint, body) {
            const res = await fetch('/api/' + endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'omit',
                body: JSON.stringify(body)
            })
            if (!res.ok) {
                let code = ''
                try { code = (await res.json())?.error?.code || '' } catch (e) { /* ignore */ }
                const err = new Error(`HTTP ${res.status}${code ? ' ' + code : ''}`)
                err.status = res.status
                err.code = code
                throw err
            }
            return res.json()
        },

        fetchNote: async function (noteId) {
            const token = this.getToken()
            if (token) {
                try {
                    return await this.callApi('notes/show', { noteId, i: token })
                } catch (e) {
                    // 토큰 문제일 때만 비로그인으로 재시도
                    if (e.status !== 401 && e.status !== 403) throw e
                    console.warn('[MMD] 토큰 인증 실패, 비로그인으로 재시도:', e.message)
                }
            }
            return this.callApi('notes/show', { noteId })
        },

        download: async function (btn, noteId, isExist) {
            const pattern = (await GM_getValue('filename', DEFAULT_FILENAME)).replace(/\n/g, '')
            const saveHistory = await GM_getValue('save_history', true)

            let note
            try {
                note = await this.fetchNote(noteId)
            } catch (e) {
                const restricted = /CONTENT_RESTRICTED/.test(e.code || '')
                this.setStatus(btn, 'failed', restricted ? lang.needLogin : lang.failed)
                console.error('[MMD] 노트 정보 로드 실패:', e)
                return
            }

            // 본문 없는 순수 리노트 / 인용 노트의 미디어도 처리
            if ((!note.files || note.files.length === 0) && note.renote && note.renote.files && note.renote.files.length > 0) {
                note = note.renote
                noteId = note.id
            }

            const files = (note.files || []).filter(f => f.url)
            if (files.length === 0) {
                this.setStatus(btn, 'failed', lang.noMedia)
                return
            }

            const user = note.user || {}
            const invalid = { '\\': '＼', '/': '／', '|': '｜', '<': '＜', '>': '＞', ':': '：', '*': '＊', '?': '？', '"': '＂' }
            const sanitize = str => String(str || '').replace(/[\\/:*?"<>|]/g, c => invalid[c] || c)

            const info = {
                'user-name': sanitize(user.name || user.username || 'unknown'),
                'user-id': sanitize(user.username || user.id || 'unknown'),
                'note-id': noteId,
                'date': (note.createdAt || '').slice(0, 10).replace(/-/g, ''),
            }

            let done = 0
            let failed = false
            const total = files.length

            files.forEach((file, i) => {
                const url = file.url

                const fileInfo = Object.assign({}, info, { index: String(i).padStart(2, '0') })

                // ── 확장자 결정: URL의 실제 확장자 → 서버가 판별한 MIME → file.name 순 ──
                //  file.name은 업로더가 입력한 값이라 신뢰할 수 없음
                //  (예: file.name="00.jpg"인데 url은 ...webp 인 경우가 빈번)
                let urlPath = ''
                try { urlPath = new URL(url, location.href).pathname } catch (e) { urlPath = url.split('?')[0].split('#')[0] }
                const urlExtMatch = urlPath.match(/\.([a-z0-9]{2,5})$/i)
                const nameExtMatch = (file.name || '').match(/\.([a-z0-9]{2,5})$/i)
                const urlExt = urlExtMatch ? urlExtMatch[1].toLowerCase() : ''
                const mimeExt = MIME_EXT[(file.type || '').toLowerCase()] || ''
                const nameExt = nameExtMatch ? nameExtMatch[1].toLowerCase() : ''
                const ext = urlExt || mimeExt || nameExt || 'bin'

                // WebP / AVIF → PNG로 변환
                //  (Misskey의 webpublic 정책상 webp로 재인코딩되어 서빙되는데,
                //   카카오톡 등 일부 클라이언트는 webp 확장자/매직을 거부함)
                const needsConversion = (ext === 'webp' || ext === 'avif')
                const finalExt = needsConversion ? 'png' : ext

                const nameFor = e => this.buildFilename(pattern, Object.assign({}, fileInfo, { 'file-ext': e })) + '.' + e

                const onDone = () => {
                    done++
                    if (done === total && !failed) {
                        this.setStatus(btn, 'completed', lang.completed)
                        if (saveHistory && !isExist && !history.includes(noteId)) {
                            history.push(noteId)
                            this.saveHistory(noteId)
                        }
                    }
                }
                const onError = (e) => {
                    failed = true
                    this.setStatus(btn, 'failed', lang.failed)
                    console.error('[MMD] 다운로드 실패:', url, e)
                }
                const direct = e => GM_download({ url, name: nameFor(e), onload: onDone, onerror: onError, ontimeout: onError })

                if (needsConversion) {
                    // 변환 실패(리모트 서버의 CORS 차단 등) 시 원본 형식 그대로 저장
                    this.convertToPng(url, nameFor(finalExt), onDone, (e) => {
                        console.warn('[MMD] PNG 변환 실패, 원본 형식으로 저장:', url, e)
                        direct(ext)
                    })
                } else {
                    direct(finalExt)
                }
            })
        },

        convertToPng: function (url, filename, onDone, onError) {
            // fetch로 blob 수신 → ImageBitmap(or <img>) → canvas → PNG 변환
            fetch(url, { credentials: 'omit' })
                .then(r => {
                    if (!r.ok) throw new Error(`HTTP ${r.status}`)
                    return r.blob()
                })
                .then(blob => {
                    // createImageBitmap을 우선 시도, 실패하면 <img>로 폴백
                    if (typeof createImageBitmap === 'function') {
                        return createImageBitmap(blob).catch(() => this._blobToImage(blob))
                    }
                    return this._blobToImage(blob)
                })
                .then(source => {
                    const w = source.width || source.naturalWidth
                    const h = source.height || source.naturalHeight
                    const canvas = document.createElement('canvas')
                    canvas.width = w
                    canvas.height = h
                    const ctx = canvas.getContext('2d')
                    ctx.drawImage(source, 0, 0)
                    if (typeof source.close === 'function') source.close()
                    canvas.toBlob(pngBlob => {
                        if (!pngBlob) { onError(new Error('toBlob failed')); return }
                        const a = document.createElement('a')
                        a.href = URL.createObjectURL(pngBlob)
                        a.download = filename
                        document.body.appendChild(a)
                        a.click()
                        document.body.removeChild(a)
                        setTimeout(() => URL.revokeObjectURL(a.href), 1000)
                        onDone()
                    }, 'image/png')
                })
                .catch(onError)
        },

        _blobToImage: function (blob) {
            return new Promise((resolve, reject) => {
                const img = new Image()
                const objectUrl = URL.createObjectURL(blob)
                img.onload = () => { resolve(img); URL.revokeObjectURL(objectUrl) }
                img.onerror = () => { reject(new Error('image load failed')); URL.revokeObjectURL(objectUrl) }
                img.src = objectUrl
            })
        },

        buildFilename: function (pattern, info) {
            return pattern.replace(/\{([^{}]+)\}/g, (match, key) =>
                info[key] !== undefined ? info[key] : match
            )
        },

        setStatus: function (btn, status, label) {
            btn.classList.remove('download', 'loading', 'completed', 'failed')
            btn.classList.add(status)
            const labelEl = btn.querySelector('.mmd-label')
            if (labelEl) labelEl.textContent = label
            btn.title = label
        },

        storage: async function () {
            return await GM_getValue('download_history', [])
        },

        saveHistory: async function (noteId) {
            await GM_setValue('download_history', history)
        },

        openSettings: async function () {
            document.querySelector('.mmd-overlay')?.remove()

            const overlay = document.createElement('div')
            overlay.className = 'mmd-overlay'

            const dialog = document.createElement('div')
            dialog.className = 'mmd-dialog'

            dialog.innerHTML = `
                <h3 class="mmd-dialog-title">${lang.settingsTitle}</h3>
                <div class="mmd-dialog-section">
                    <label class="mmd-dialog-label">
                        <span>${lang.filenamePattern}</span>
                        <textarea class="mmd-textarea" id="mmd-filename"></textarea>
                    </label>
                    <div class="mmd-tags">
                        <span class="mmd-tag" data-val="{user-name}" title="유저 표시 이름">{user-name}</span>
                        <span class="mmd-tag" data-val="{user-id}" title="유저 ID">{user-id}</span>
                        <span class="mmd-tag" data-val="{note-id}" title="노트 ID">{note-id}</span>
                        <span class="mmd-tag" data-val="{date}" title="날짜 YYYYMMDD">{date}</span>
                        <span class="mmd-tag" data-val="{index}" title="파일 순서 (00, 01...)">{index}</span>
                    </div>
                </div>
                <div class="mmd-dialog-section">
                    <label class="mmd-checkbox-label">
                        <input type="checkbox" id="mmd-save-history" ${(await GM_getValue('save_history', true)) ? 'checked' : ''}>
                        <span>${lang.saveHistory}</span>
                    </label>
                    <span class="mmd-clear" id="mmd-clear">${lang.clearHistory}</span>
                </div>
                <div class="mmd-dialog-footer">
                    <button class="mmd-save-btn" id="mmd-save">${lang.save}</button>
                </div>
            `

            overlay.appendChild(dialog)
            document.body.appendChild(overlay)
            document.getElementById('mmd-filename').value = await GM_getValue('filename', DEFAULT_FILENAME)

            dialog.querySelectorAll('.mmd-tag').forEach(tag => {
                tag.addEventListener('click', () => {
                    const ta = document.getElementById('mmd-filename')
                    const start = ta.selectionStart
                    const end = ta.selectionEnd
                    const val = tag.dataset.val
                    ta.value = ta.value.slice(0, start) + val + ta.value.slice(end)
                    ta.selectionStart = ta.selectionEnd = start + val.length
                    ta.focus()
                })
            })

            document.getElementById('mmd-save').addEventListener('click', async () => {
                await GM_setValue('filename', document.getElementById('mmd-filename').value)
                await GM_setValue('save_history', document.getElementById('mmd-save-history').checked)
                overlay.remove()
            })

            document.getElementById('mmd-clear').addEventListener('click', async () => {
                if (confirm(lang.clearConfirm)) {
                    history = []
                    await GM_setValue('download_history', [])
                }
            })

            overlay.addEventListener('click', e => {
                if (e.target === overlay) overlay.remove()
            })
        },

        language: {
            en: {
                download: 'Download', loading: 'Downloading...', completed: 'Downloaded',
                failed: 'Failed', noMedia: 'No media', needLogin: 'Login required', settings: 'MMD Settings',
                settingsTitle: 'Misskey Media Downloader — Settings',
                filenamePattern: 'Filename Pattern', saveHistory: 'Remember download history',
                clearHistory: '(Clear)', clearConfirm: 'Clear download history?', save: 'Save'
            },
            ko: {
                download: '다운로드', loading: '다운로드 중...', completed: '완료',
                failed: '실패', noMedia: '미디어 없음', needLogin: '로그인 필요', settings: 'MMD 설정',
                settingsTitle: '미스키 미디어 다운로더 — 설정',
                filenamePattern: '파일명 패턴', saveHistory: '다운로드 기록 저장',
                clearHistory: '(초기화)', clearConfirm: '다운로드 기록을 초기화할까요?', save: '저장'
            },
            ja: {
                download: 'ダウンロード', loading: 'ダウンロード中...', completed: '完了',
                failed: '失敗', noMedia: 'メディアなし', needLogin: 'ログインが必要', settings: 'MMD 設定',
                settingsTitle: 'Misskey メディアダウンローダー — 設定',
                filenamePattern: 'ファイル名パターン', saveHistory: 'ダウンロード履歴を保存',
                clearHistory: '(クリア)', clearConfirm: 'ダウンロード履歴をクリアしますか？', save: '保存'
            }
        },

        svgIcon: `<svg class="mmd-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
            <g class="icon-download"><path d="M3,14 v5 q0,2 2,2 h14 q2,0 2,-2 v-5 M7,10 l4,4 q1,1 2,0 l4,-4 M12,3 v11" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></g>
            <g class="icon-loading" style="display:none"><circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="3" opacity="0.3"/><path d="M12,2 a10,10 0 0 1 10,10" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/></g>
            <g class="icon-completed" style="display:none"><path d="M3,14 v5 q0,2 2,2 h14 q2,0 2,-2 v-5 M7,10 l3,4 q1,1 2,0 l8,-11" fill="none" stroke="#86b300" stroke-width="2" stroke-linecap="round"/></g>
            <g class="icon-failed" style="display:none"><circle cx="12" cy="12" r="11" fill="#f33" opacity="0.85"/><path d="M14,5 a1,1 0 0 0 -4,0 l0.5,9.5 a1.5,1.5 0 0 0 3,0 z M12,17 a2,2 0 0 0 0,4 a2,2 0 0 0 0,-4" fill="#fff"/></g>
        </svg>`,

        css: `
/* ── MMD 버튼 ── */
.mmd-btn {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 12px;
    margin-left: 4px;
    border: none;
    border-radius: 99px;
    font-size: 12px;
    font-weight: bold;
    cursor: pointer;
    transition: background 0.2s, opacity 0.2s;
    background: transparent;
    color: var(--MI_THEME-accent, var(--accent, #86b300));
    vertical-align: middle;
    white-space: nowrap;
}
.mmd-btn:hover { background: rgba(134,179,0,0.12); }
.mmd-btn.loading { opacity: 0.6; cursor: default; }
.mmd-btn.completed { color: #888; }
.mmd-btn.failed { color: #e33; }

.mmd-btn .mmd-icon { width: 16px; height: 16px; flex-shrink: 0; }
.mmd-label { font-size: 12px; }

/* 아이콘 상태 전환 */
.mmd-btn.download .icon-download { display: unset; }
.mmd-btn.download .icon-loading,
.mmd-btn.download .icon-completed,
.mmd-btn.download .icon-failed { display: none; }

.mmd-btn.loading .icon-loading { display: unset !important; }
.mmd-btn.loading .icon-download,
.mmd-btn.loading .icon-completed,
.mmd-btn.loading .icon-failed { display: none !important; }

.mmd-btn.completed .icon-completed { display: unset !important; }
.mmd-btn.completed .icon-download,
.mmd-btn.completed .icon-loading,
.mmd-btn.completed .icon-failed { display: none !important; }

.mmd-btn.failed .icon-failed { display: unset !important; }
.mmd-btn.failed .icon-download,
.mmd-btn.failed .icon-loading,
.mmd-btn.failed .icon-completed { display: none !important; }

.mmd-btn.loading .mmd-icon { animation: mmd-spin 1s linear infinite; }
@keyframes mmd-spin { to { transform: rotate(360deg); } }

/* ── 설정 다이얼로그 ── */
.mmd-overlay {
    position: fixed; inset: 0;
    background: rgba(0,0,0,0.65);
    z-index: 99999;
    display: flex; align-items: center; justify-content: center;
}
.mmd-dialog {
    background: #1e1e2e;
    border: 1px solid #86b30044;
    border-radius: 14px;
    padding: 28px 32px;
    width: 480px; max-width: 95vw;
    color: #e0e0e0;
    font-family: system-ui, sans-serif;
    box-shadow: 0 8px 40px #0006;
}
.mmd-dialog-title { margin: 0 0 20px; font-size: 16px; color: #86b300; }
.mmd-dialog-section { margin-bottom: 18px; padding-bottom: 18px; border-bottom: 1px solid #ffffff11; }
.mmd-dialog-label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: #aaa; }
.mmd-textarea {
    width: 100%; min-height: 60px; padding: 8px;
    border-radius: 8px; border: 1px solid #86b30055;
    background: #0d0d1a; color: #fff; font-size: 13px;
    resize: vertical; box-sizing: border-box;
}
.mmd-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.mmd-tag {
    padding: 3px 10px; border-radius: 20px;
    border: 1px solid #86b300; color: #86b300;
    font-size: 12px; cursor: pointer; transition: background 0.15s;
}
.mmd-tag:hover { background: #86b30022; }
.mmd-checkbox-label { display: flex; align-items: center; gap: 8px; font-size: 13px; cursor: pointer; }
.mmd-clear { margin-left: 12px; color: #86b300; font-size: 12px; cursor: pointer; text-decoration: underline; }
.mmd-dialog-footer { display: flex; justify-content: flex-end; }
.mmd-save-btn {
    padding: 8px 24px; border-radius: 20px; border: none;
    background: #86b300; color: #fff; font-weight: bold;
    font-size: 14px; cursor: pointer; transition: background 0.15s;
}
.mmd-save-btn:hover { background: #6d9200; }
`
    }
})()

MMD.init()
