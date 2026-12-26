<script>
/*
 * Copyright (C) 2026 汪立 · PrivacyGuard 脱敏卫士
 * SPDX-License-Identifier: GPL-3.0-only
 * 本文件是 PrivacyGuard 脱敏卫士 的组成部分，按 GNU GPL 第 3 版授权。
 * 附加条款（署名、来源、名称）见仓库根目录的 NOTICE；修改或再分发时必须保留本声明。
 * This file is part of PrivacyGuard 脱敏卫士, licensed under GPL-3.0-only; see NOTICE for additional terms.
 */

    let pyBridge = null;
    let webChannelReady = false;

    document.addEventListener('DOMContentLoaded', function() {
        // 初始化 QWebChannel
        if (typeof qt !== 'undefined' && qt.webChannelTransport) {
            try {
                new QWebChannel(qt.webChannelTransport, function(channel) {
                    pyBridge = channel.objects.pyBridge;
                    if (pyBridge) {
                        webChannelReady = true;
                        // On a fast document switch Qt can report the prior blank page only.
                        const loaded = () => pyBridge.preview_loaded(window.location.href);
                        if (document.readyState === 'complete') loaded();
                        else window.addEventListener('load', loaded, { once: true });
                    }
                });
            } catch (e) {
                console.error('QWebChannel error:', e);
            }
        }
        if (document.body.dataset.pgReadonly !== '1') setupContextMenu();
    });

    // v35.1: 备用右键位置（用于复杂 DOM 结构中 getSelection() 返回空值的情况）
    let lastContextMenuEvent = null;

    function setupContextMenu() {
        // v35.1: 使用捕获阶段监听（更可靠，在事件冒泡前捕获）
        document.addEventListener('contextmenu', function(e) {
            e.preventDefault();
            lastContextMenuEvent = {
                clientX: e.clientX,
                clientY: e.clientY,
                target: e.target
            };
            handleContextMenu(e);
        }, true);  // true = 捕获阶段

        // v35.1: mousedown 事件预先保存右键位置（备用方案）
        document.addEventListener('mousedown', function(e) {
            if (e.button === 2) {  // 右键
                lastContextMenuEvent = {
                    clientX: e.clientX,
                    clientY: e.clientY,
                    target: e.target
                };
            }
        }, true);

        document.addEventListener('click', function(e) {
            if (!e.target.closest('#redaction-menu')) {
                hideContextMenu();
            }
        });
    }

    // v35.1: 增强的右键菜单处理函数
    function handleContextMenu(e) {
        const target = e.target;
        let selection = window.getSelection();
        let selectedText = selection.toString().trim();

        // 查找点击的目标是否是手动脱敏标记或其内部元素
        let highlightElement = target.closest('.manual-highlight');

        // 点击手动脱敏标记
        if (highlightElement && !selectedText) {
            console.log('[ContextMenu] 点击了手动脱敏标记');
            showRemoveMenu(e.clientX, e.clientY, highlightElement);
            return;
        }

        // 选择了文本（主要路径）
        if (selectedText.length > 0) {
            // v36.5: 移除敏感信息日志，仅记录操作类型
            console.log('[ContextMenu] 选择了文本（已隐藏内容）');
            try {
                const range = selection.getRangeAt(0);
                showAddMenu(e.clientX, e.clientY, selection, selectedText);
            } catch (err) {
                console.warn('[ContextMenu] getRangeAt 失败，尝试备用方案:', err);
                // 备用方案：使用预先保存的位置
                if (lastContextMenuEvent) {
                    tryFallbackTextDetection(e, target);
                }
            }
            return;
        }

        // v35.1: 备用方案 - 尝试从点击位置获取文本
        console.log('[ContextMenu] getSelection() 为空，尝试备用检测');
        tryFallbackTextDetection(e, target);
    }

    // v35.1: 备用文本检测（当 window.getSelection() 失败时）
    function tryFallbackTextDetection(e, target) {
        // 方案1: 检查目标元素是否包含文本
        let textElement = target;

        // 向上查找包含 data-key 的文本块
        for (let i = 0; i < 10 && textElement; i++) {
            if (textElement.dataset && textElement.dataset.key) {
                console.log('[tryFallbackTextDetection] 找到 data-key 元素:', textElement.dataset.key);
                // 显示一个提示菜单（v36.1 安全修复：使用配置对象）
                const menu = createMenu([
                    { text: '请在文本上拖动选择后再右键', disabled: true }
                ]);
                positionMenu(menu, e.clientX, e.clientY);
                setTimeout(hideContextMenu, 2000);
                return;
            }
            textElement = textElement.parentNode;
        }

        // 未找到 data-key，显示提示
        console.warn('[tryFallbackTextDetection] 未找到有效的文本块');
    }

    function showRemoveMenu(x, y, element) {
        const key = element.dataset.key;
        const start = parseInt(element.dataset.start);
        const end = parseInt(element.dataset.end);

        console.log('[showRemoveMenu] key:', key, 'start:', start, 'end:', end);

        // v36.1 安全修复：使用配置对象替代 HTML 字符串
        const menu = createMenu([
            { text: '❌ 撤销脱敏', action: 'remove', key: key, start: start, end: end }
        ]);
        positionMenu(menu, x, y);
        attachMenuHandlers();
    }

    function showAddMenu(x, y, selection, selectedText) {
        const range = selection.getRangeAt(0);
        const textInfo = findTextPosition(selectedText, range);

        const buttonConfigs = !textInfo ? [
            { text: '请在同一段内选择，或到下方附加内容中标记', disabled: true }
        ] : [
            { text: '🎯 选中区域添加脱敏', action: 'add-exact', ...textInfo },
            { text: '📄 全文脱敏相同文字', action: 'add-global', ...textInfo }
        ];
        const menu = createMenu(buttonConfigs);
        positionMenu(menu, x, y);
        attachMenuHandlers();
    }

    function attachMenuHandlers() {
        const menu = document.getElementById('redaction-menu');
        if (!menu) return;

        menu.querySelectorAll('button').forEach(btn => {
            btn.addEventListener('click', function(e) {
                e.preventDefault();
                e.stopPropagation();
                const action = this.dataset.action;
                const key = this.dataset.key;
                const start = parseInt(this.dataset.start);
                const end = parseInt(this.dataset.end);
                const text = this.pgSelectedText;

                if (action === 'remove') {
                    callRemove(key, start, end);
                } else if (action === 'add-exact') {
                    callAddExact(key, start, end, text);
                } else if (action === 'add-global') {
                    callAddGlobal(key, start, end, text);
                }
            });
        });
    }

    function afterChange(accepted) {
        if (accepted) window.getSelection().removeAllRanges();
    }

    function callRemove(key, start, end) {
        if (pyBridge && webChannelReady) {
            pyBridge.remove_manual_redaction(document.body.dataset.pgSession, key, start, end, afterChange);
        }
        hideContextMenu();
    }

    function callAddExact(key, start, end, text) {
        if (pyBridge && webChannelReady) {
            pyBridge.add_manual_redaction(document.body.dataset.pgSession, key, start, end, text, afterChange);
        }
        hideContextMenu();
    }

    function callAddGlobal(key, start, end, text) {
        if (pyBridge && webChannelReady) {
            pyBridge.add_manual_redaction_global(document.body.dataset.pgSession, key, start, end, text, afterChange);
        }
        hideContextMenu();
    }

    // The DOM counts UTF-16 code units. The source map counts Unicode code
    // points and includes one character for each Word text-wrapping break.
    function sourceText(fragment) {
        fragment.querySelectorAll('br').forEach(br => br.replaceWith('\n'));
        return fragment.textContent;
    }

    function findTextPosition(selectedText, range) {
        try {
            const node = range.commonAncestorContainer;
            const container = node.nodeType === 1 ? node : node.parentElement;
            const element = container?.closest('[data-word-block="1"][data-key]');
            if (!element || document.body.dataset.pgReadonly === '1') return null;
            const prefix = document.createRange();
            prefix.selectNodeContents(element);
            prefix.setEnd(range.startContainer, range.startOffset);
            const before = sourceText(prefix.cloneContents());
            const raw = sourceText(range.cloneContents());
            const text = raw.trim();
            const normalize = value => value.trim().replace(/\s+/g, '');
            if (!text || normalize(text) !== normalize(selectedText)) return null;
            const padding = Array.from(raw).length - Array.from(raw.trimStart()).length;
            const start = Number(element.dataset.start || 0) + Array.from(before).length + padding;
            return { key: element.dataset.key, start, end: start + Array.from(text).length, textData: text };
        } catch (_) {
            return null;
        }
    }

    const wordSlots = new WeakMap();
    function collectSlots(el) {
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
        let offset = Number(el.dataset.start || 0);
        const slots = [];
        let node;
        while ((node = walker.nextNode())) {
            if (node.nodeName === 'BR') {
                offset += 1;
            } else if (node.nodeType === Node.TEXT_NODE && node.length) {
                const text = node.nodeValue;
                const end = offset + Array.from(text).length;
                slots.push({start: offset, end, text, node});
                offset = end;
            }
        }
        for (const slot of slots) {
            const holder = document.createElement('span');
            slot.node.replaceWith(holder);
            holder.append(slot.node);
            slot.node = holder;
        }
        wordSlots.set(el, slots);
        return slots;
    }

    window.pgRenderWord = function(el, changes) {
        if (!changes.length && !wordSlots.has(el)) return;
        const details = el.closest('details');
        if (changes.length && details) details.open = true;
        const slots = wordSlots.get(el) || collectSlots(el);
        const right = document.body.dataset.pgReadonly === '1';
        let first = 0;
        for (const slot of slots) {
            while (first < changes.length && changes[first].end <= slot.start) first++;
            if (first >= changes.length || changes[first].start >= slot.end) {
                if (slot.edited) slot.node.textContent = slot.text;
                slot.edited = false;
                continue;
            }
            const content = document.createDocumentFragment();
            const chars = Array.from(slot.text);
            let cursor = 0;
            for (let i = first; i < changes.length && changes[i].start < slot.end; i++) {
                const item = changes[i];
                const a = Math.max(0, item.start - slot.start);
                const b = Math.min(chars.length, item.end - slot.start);
                if (cursor < a) content.append(chars.slice(cursor, a).join(''));
                if (!right || item.start >= slot.start) {
                    const mark = document.createElement('mark');
                    const manual = item.source === 'manual';
                    mark.className = right ? 'replace-preview-highlight' :
                        (manual ? 'manual-highlight' : 'ocr-highlight');
                    mark.dataset.source = item.source;
                    mark.dataset.key = el.dataset.key;
                    mark.dataset.start = item.manual_start ?? item.start;
                    mark.dataset.end = item.manual_end ?? item.end;
                    mark.title = manual ? '手动脱敏' : (item.rule_name || (right ? '文本替换' : '智能脱敏'));
                    mark.textContent = right ? item.replacement : chars.slice(a, b).join('');
                    content.append(mark);
                }
                cursor = b;
            }
            if (cursor < chars.length) content.append(chars.slice(cursor).join(''));
            slot.node.replaceChildren(content);
            slot.edited = true;
        }
    };

    // v36.1 安全修复：使用 DOM 方法替代 innerHTML，防止 XSS
    function createMenu(buttonConfigs) {
        hideContextMenu();
        const menu = document.createElement('div');
        menu.id = 'redaction-menu';
        menu.style.cssText = 'position:fixed; background:white; border:1px solid #ddd; border-radius:8px; box-shadow:0 4px 12px rgba(0,0,0,0.15); padding:8px 0; z-index:10000; min-width:150px;';

        const buttonStyle = 'display:block; width:100%; padding:8px 16px; border:none; background:none; text-align:left; cursor:pointer; font-size:14px; color:#333;';

        // 安全创建按钮元素，避免使用 innerHTML
        buttonConfigs.forEach(config => {
            const btn = document.createElement('button');
            btn.style.cssText = buttonStyle;
            btn.onmouseover = () => btn.style.backgroundColor = '#f5f5f5';
            btn.onmouseout = () => btn.style.backgroundColor = 'transparent';

            // 设置按钮文本（自动转义 HTML）
            btn.textContent = config.text || '';

            // 设置 data 属性
            if (config.action) btn.setAttribute('data-action', config.action);
            if (config.key !== undefined) btn.setAttribute('data-key', config.key);
            if (config.start !== undefined) btn.setAttribute('data-start', config.start);
            if (config.end !== undefined) btn.setAttribute('data-end', config.end);
            if (config.textData !== undefined) btn.pgSelectedText = config.textData;

            // 设置 disabled 状态
            if (config.disabled) {
                btn.disabled = true;
                btn.style.color = '#999';
                btn.style.cursor = 'default';
            }

            menu.appendChild(btn);
        });

        document.body.appendChild(menu);
        return menu;
    }

    function positionMenu(menu, x, y) {
        menu.style.display = 'block';
        menu.style.left = x + 'px';
        menu.style.top = y + 'px';
    }

    function hideContextMenu() {
        const menu = document.getElementById('redaction-menu');
        if (menu) menu.remove();
    }
</script>
