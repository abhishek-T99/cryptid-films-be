/* Markdown toolbar for the CMS.
 *
 * Deliberately small: each action either wraps the selection or prefixes the
 * selected lines. No parsing, no preview, no third-party editor — the site
 * renders the Markdown, and a second implementation here could only disagree
 * with it.
 *
 * Every edit goes through document.execCommand('insertText') where available
 * so the browser keeps its own undo stack; assigning to textarea.value would
 * silently destroy it, which is the kind of thing an editor notices only
 * after losing a paragraph.
 */
(function () {
  'use strict'

  var WRAP = { bold: '**', italic: '_' }
  var PREFIX = { heading: '## ', ul: '- ', ol: '1. ', quote: '> ' }

  function replaceSelection(area, text, selectStart, selectLength) {
    area.focus()
    var ok = false
    try {
      ok = document.execCommand('insertText', false, text)
    } catch (e) {
      ok = false
    }
    if (!ok) {
      // Fallback for browsers that dropped execCommand. Undo history is lost
      // here, which is why it is the fallback and not the primary path.
      var start = area.selectionStart
      area.value =
        area.value.slice(0, start) +
        text +
        area.value.slice(area.selectionEnd)
      area.selectionStart = area.selectionEnd = start + text.length
    }
    if (selectStart !== undefined) {
      area.selectionStart = selectStart
      area.selectionEnd = selectStart + selectLength
    }
    area.dispatchEvent(new Event('input', { bubbles: true }))
  }

  function apply(area, action) {
    var start = area.selectionStart
    var end = area.selectionEnd
    var selected = area.value.slice(start, end)

    if (WRAP[action]) {
      var mark = WRAP[action]
      replaceSelection(area, mark + selected + mark, start + mark.length, selected.length)
      return
    }

    if (action === 'link') {
      var label = selected || 'link text'
      replaceSelection(area, '[' + label + '](https://)', start + label.length + 3, 8)
      return
    }

    if (PREFIX[action]) {
      // Operate on whole lines: a list marker halfway through a line is not
      // a list.
      var lineStart = area.value.lastIndexOf('\n', start - 1) + 1
      var block = area.value.slice(lineStart, end)
      var lines = block.split('\n')
      var numbered = action === 'ol'
      var out = lines
        .map(function (line, i) {
          return (numbered ? i + 1 + '. ' : PREFIX[action]) + line
        })
        .join('\n')
      area.selectionStart = lineStart
      area.selectionEnd = end
      replaceSelection(area, out)
    }
  }

  function wire(wrap) {
    if (wrap.dataset.markdownReady) return
    var area = wrap.querySelector('textarea')
    if (!area) return
    wrap.dataset.markdownReady = '1'

    wrap.querySelectorAll('[data-md]').forEach(function (button) {
      button.addEventListener('click', function () {
        apply(area, button.dataset.md)
      })
    })

    var count = document.createElement('span')
    count.className = 'cms-markdown-count'
    var update = function () {
      var n = area.value.length
      count.textContent = n + (n === 1 ? ' character' : ' characters')
    }
    area.addEventListener('input', update)
    update()
    wrap.querySelector('.cms-markdown-toolbar').appendChild(count)
  }

  function init(root) {
    ;(root || document).querySelectorAll('[data-markdown-editor]').forEach(wire)
  }

  document.addEventListener('DOMContentLoaded', function () {
    init(document)
  })

  // Inlines are added after load; django.jQuery broadcasts formset:added.
  if (window.django && window.django.jQuery) {
    window.django.jQuery(document).on('formset:added', function (event) {
      init(event.target)
    })
  }
})()
