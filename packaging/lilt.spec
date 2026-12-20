# Built by packaging/build-rpm.sh, which passes the version and source dir:
#   rpmbuild -bb --define "lilt_version X.Y.Z" --define "lilt_src DIR" lilt.spec
%global app_id io.github.brent_holden.Lilt
# The private Python runtime in /usr/lib/lilt/python bundles its own copies
# of native libraries (renamed by auditwheel, e.g. libgomp-6a29c32d.so).
# Keep RPM from turning them into requirements nothing provides, or into
# provides other packages could pick up.
%global __requires_exclude_from ^/usr/lib/lilt/python/.*$
%global __provides_exclude_from ^/usr/lib/lilt/python/.*$

Name:           lilt
Version:        %{lilt_version}
Release:        1%{?dist}
Summary:        Live translation for everything you hear

License:        GPL-3.0-or-later
URL:            https://github.com/brent-holden/lilt

BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib
BuildRequires:  python3
BuildRequires:  python3-pip
BuildRequires:  python3-gobject
BuildRequires:  gtk4
BuildRequires:  libadwaita
BuildRequires:  gstreamer1-plugins-good
BuildRequires:  pipewire-pulseaudio

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       gstreamer1
Requires:       gstreamer1-plugins-base
Requires:       gstreamer1-plugins-good
Requires:       pipewire-pulseaudio
# pactl finds the default output and input
Requires:       pulseaudio-utils
# For the Parakeet speech model; Whisper works without it.
Recommends:     python3-onnxruntime

%description
Lilt listens to an audio input, detects the language being spoken or sung,
and shows a live translation into the language you choose. Speech
recognition and translation run locally; audio is not uploaded.

%prep

%build

%install
%{lilt_src}/packaging/stage.sh %{buildroot}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=%{buildroot}/usr/lib/lilt/python:%{buildroot}%{_datadir}/lilt \
    python3 -m unittest discover -s %{lilt_src}/tests -v

%files
%license %{_datadir}/licenses/lilt/LICENSE
%doc %{_datadir}/doc/lilt/README.md
%{_bindir}/lilt
%{_prefix}/lib/lilt/
%{_datadir}/lilt/
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/metainfo/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg

%changelog
* %{lilt_date} Brent Holden <brent.holden@gmail.com> - %{lilt_version}-1
- Lilt %{lilt_version}; see https://github.com/brent-holden/lilt/releases