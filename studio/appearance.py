"""Low cost, reversible appearance preview for Studio.

Switching the global Adwaita variant can parse the full system theme and
invalidate the GTK icon cache. A draft can change several times per second.
Use the same named colours as the system widgets until the edit is saved.
On open, save, external changes and high contrast use the native scheme.
"""
from gi.repository import Gtk

class Palette:
    def __init__(self,display):
        self.display=display
        self.provider=None
        self.dark=None

    def set(self,dark):
        if self.dark==dark:return
        if self.provider:
            Gtk.StyleContext.remove_provider_for_display(self.display,self.provider)
            self.provider=None
        self.dark=dark
        if dark is None:return
        ink='#f7f7f7' if dark else '#303337'
        base='#242528' if dark else '#fafafb'
        shade='rgba(0,0,0,.35)' if dark else 'rgba(24,24,24,.08)'
        definitions={
            'window_bg':base,'view_bg':'#1d1e20' if dark else 'white',
            'headerbar_bg':'#303236' if dark else base,'headerbar_backdrop':base,
            'sidebar_bg':'#303236' if dark else '#ebedf0',
            'sidebar_backdrop':'#292a2c' if dark else '#f0f1f3',
            'secondary_sidebar_bg':'#292a2c' if dark else '#f2f3f4',
            'secondary_sidebar_backdrop':'#242528' if dark else '#f8f8fa',
            'card_bg':'rgba(255,255,255,.08)' if dark else 'white',
            'dialog_bg':'#353639' if dark else base,'popover_bg':'#353639' if dark else base,
            'accent':'#70b7ff' if dark else '#1464a8',
        }
        for group in ('window','view','headerbar','sidebar','secondary_sidebar','card','dialog','popover','thumbnail'):
            definitions[group+'_fg']=ink
        for shade_key in ('headerbar_border','sidebar_border','sidebar_shade','secondary_sidebar_shade',
                          'secondary_sidebar_border','card_shade','shade','popover_shade'):
            definitions[shade_key]=shade
        css='\n'.join('@define-color '+k+'_color '+v+';' for k,v in definitions.items())
        self.provider=Gtk.CssProvider()
        self.provider.load_from_string(css)
        Gtk.StyleContext.add_provider_for_display(self.display,self.provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION-1)

