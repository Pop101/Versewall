PREFIX ?= /usr/local
LIBDIR ?= $(PREFIX)/lib/versewall
DATADIR ?= $(PREFIX)/share
UUID = versewall@pop101.github.io

.PHONY: all install check
all:
	@echo "Run make install to install Versewall, or make check to run unit tests."

install:
	install -d "$(DESTDIR)$(PREFIX)/bin" "$(DESTDIR)$(LIBDIR)/versewall"
	install -m644 versewall/*.py "$(DESTDIR)$(LIBDIR)/versewall/"
	sed 's|@libdir@|$(LIBDIR)|g' bin/versewall.in > "$(DESTDIR)$(PREFIX)/bin/versewall"
	chmod 755 "$(DESTDIR)$(PREFIX)/bin/versewall"
	install -Dm644 data/io.github.Pop101.Versewall.desktop "$(DESTDIR)$(DATADIR)/applications/io.github.Pop101.Versewall.desktop"
	install -d "$(DESTDIR)$(DATADIR)/gnome-shell/extensions/$(UUID)"
	install -m644 gnome/* "$(DESTDIR)$(DATADIR)/gnome-shell/extensions/$(UUID)/"

check:
	python3 -m unittest discover -s tests -p 'test_*.py'
