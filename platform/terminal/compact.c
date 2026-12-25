/* GTK3 module loaded ONLY by the Next's dedicated GNOME Terminal launcher.
 * Public GTK3/VTE ABI declarations keep Gtk development headers optional.
 * GIO/GObject headers are required when compiling locally. No symbol interposing.
 */
#include <gio/gio.h>
#include <gmodule.h>
#include <string.h>
typedef struct _GtkWidget GtkWidget;
typedef struct _GtkCssProvider GtkCssProvider;
typedef struct _GtkStyleContext GtkStyleContext;
typedef struct { double red,green,blue,alpha; } RGBA;
extern GType gtk_widget_get_type(void);
extern GtkCssProvider *gtk_css_provider_new(void);
extern gboolean gtk_css_provider_load_from_data(GtkCssProvider*,const char*,gssize,GError**);
extern gpointer gdk_screen_get_default(void);
extern void gtk_style_context_add_provider_for_screen(gpointer,gpointer,guint);
extern GList *gtk_window_list_toplevels(void);
extern void gtk_container_forall(gpointer,void(*)(GtkWidget*,gpointer),gpointer);
extern GtkStyleContext *gtk_widget_get_style_context(GtkWidget*);
extern gboolean gtk_style_context_has_class(GtkStyleContext*,const char*);
extern void gtk_style_context_add_class(GtkStyleContext*,const char*);
extern void gtk_style_context_remove_class(GtkStyleContext*,const char*);
extern const char *gtk_header_bar_get_decoration_layout(gpointer);
extern void gtk_header_bar_set_decoration_layout(gpointer,const char*);
extern void gtk_style_context_get_color(GtkStyleContext*,guint,RGBA*);
extern gboolean gdk_rgba_parse(RGBA*,const char*);
extern void vte_terminal_set_color_foreground(gpointer,const RGBA*);
extern void vte_terminal_set_color_background(gpointer,const RGBA*);
extern void vte_terminal_get_color_background_for_draw(gpointer,RGBA*);
static GSettings *settings,*profiles;
static char *default_path;
static GtkCssProvider *provider;
static guint pending;
static gboolean enabled;

static char *last_css;
static GType container_type,window_type,header_type,vte_type;
static RGBA wanted,wanted_foreground;
typedef struct { RGBA original,applied; } OwnedBackground;
static void queue(void);
typedef struct { GObject *profile;gulong signal; } ProfileWatch;
static void widget_style_event(GtkWidget *widget,gpointer unused){(void)widget;(void)unused;queue();}
static void profile_event(GSettings *s,const char *key,gpointer unused){(void)s;(void)key;(void)unused;queue();}
static void release_watch(gpointer data){ProfileWatch *watch=data;g_signal_handler_disconnect(watch->profile,watch->signal);g_object_unref(watch->profile);g_free(watch);}
static gboolean same(RGBA a,RGBA b){return a.red==b.red&&a.green==b.green&&a.blue==b.blue&&a.alpha==b.alpha;}
static void visit(GtkWidget *widget,gpointer unused){
 (void)unused;
 if(header_type&&g_type_is_a(G_OBJECT_TYPE(widget),header_type)){
  const char *saved=g_object_get_data(G_OBJECT(widget),"dw-layout");
  if(enabled){
   if(!saved){const char *layout=gtk_header_bar_get_decoration_layout(widget);g_object_set_data_full(G_OBJECT(widget),"dw-layout",g_strdup(layout?layout:"__default__"),g_free);}
   if(g_strcmp0(gtk_header_bar_get_decoration_layout(widget),"menu:minimize,maximize,close"))gtk_header_bar_set_decoration_layout(widget,"menu:minimize,maximize,close");
  }else if(saved){gtk_header_bar_set_decoration_layout(widget,strcmp(saved,"__default__")?saved:NULL);g_object_set_data(G_OBJECT(widget),"dw-layout",NULL);}
 }
 if(vte_type&&g_type_is_a(G_OBJECT_TYPE(widget),vte_type)){
  /* Native Terminal also reapplies profile colors after GTK style updates. */
  if(!g_object_get_data(G_OBJECT(widget),"dw-style-watch")){
   g_signal_connect_after(widget,"style-updated",G_CALLBACK(widget_style_event),NULL);g_object_set_data(G_OBJECT(widget),"dw-style-watch",GINT_TO_POINTER(1));
  }
  /* Only default foreground/background colors change; ANSI colors and fonts remain native. */
  OwnedBackground *owned=g_object_get_data(G_OBJECT(widget),"dw-background");RGBA current;
  vte_terminal_get_color_background_for_draw(widget,&current);
  gboolean scoped=enabled;GObject *profile=NULL;
  if(g_object_class_find_property(G_OBJECT_GET_CLASS(widget),"profile")){
   char *path=NULL;g_object_get(widget,"profile",&profile,NULL);
   if(profile){
    g_object_get(profile,"path",&path,NULL);scoped=scoped&&!g_strcmp0(path,default_path);if(g_getenv("DESKTOP_WIDGETS_TERMINAL_DIAGNOSTICS"))g_printerr("dw-profile %s %s scoped=%d\n",path,default_path,scoped);g_free(path);
    ProfileWatch *watch=g_object_get_data(G_OBJECT(widget),"dw-profile-watch");
    if(!watch||watch->profile!=profile){watch=g_new0(ProfileWatch,1);watch->profile=g_object_ref(profile);watch->signal=g_signal_connect(profile,"changed",G_CALLBACK(profile_event),NULL);g_object_set_data_full(G_OBJECT(widget),"dw-profile-watch",watch,release_watch);}
   }else scoped=FALSE;
  }
  if(scoped){
   if(!owned){owned=g_new0(OwnedBackground,1);owned->original=current;g_object_set_data_full(G_OBJECT(widget),"dw-background",owned,g_free);}
   else if(!same(current,owned->applied))owned->original=current;
   if(!same(current,wanted))vte_terminal_set_color_background(widget,&wanted);
   owned->applied=wanted;vte_terminal_set_color_foreground(widget,&wanted_foreground);
  }else if(owned){
   if(same(current,owned->applied))vte_terminal_set_color_background(widget,&owned->original);
   RGBA original_foreground;gtk_style_context_get_color(gtk_widget_get_style_context(widget),0,&original_foreground);
   if(profile&&G_IS_SETTINGS(profile)&&!g_settings_get_boolean(G_SETTINGS(profile),"use-theme-colors")){
    char *color=g_settings_get_string(G_SETTINGS(profile),"foreground-color");gdk_rgba_parse(&original_foreground,color);g_free(color);
   }
   vte_terminal_set_color_foreground(widget,&original_foreground);g_object_set_data(G_OBJECT(widget),"dw-background",NULL);
  }
  if(profile)g_object_unref(profile);
 }
 if(container_type&&g_type_is_a(G_OBJECT_TYPE(widget),container_type))gtk_container_forall(widget,visit,NULL);
}
static gboolean refresh(gpointer unused){
 (void)unused;pending=0;
 g_autofree char *owner=g_settings_get_string(settings,"terminal-theme-backup");
 enabled=g_settings_get_boolean(settings,"theme-enabled")&&g_settings_get_boolean(settings,"terminal-theme-enabled")
     &&g_settings_get_boolean(settings,"terminal-integration")&&g_strcmp0(owner,"{}");
 if(profiles){char *id=g_settings_get_string(profiles,"default");g_free(default_path);default_path=g_strdup_printf("/org/gnome/terminal/legacy/profiles:/:%s/",id);g_free(id);}
 g_autofree char *theme=g_settings_get_string(settings,"terminal-style");
 const gboolean liquid=!strcmp(theme,"liquid");
 double alpha=1-g_settings_get_int(settings,"terminal-transparency")/100.;
 double header_alpha=1-g_settings_get_int(settings,"terminal-header-transparency")/100.;
 const int red=liquid?25:24, green=liquid?35:32, blue=liquid?48:47;
 const char *foreground=liquid?"#edf3fa":"#eef3fa";
 wanted_foreground=(RGBA){(liquid?237:238)/255.,243/255.,250/255.,1};
 wanted=(RGBA){red/255.,green/255.,blue/255.,alpha};
 /* GTK CSS takes '.' in every locale, unlike printf with %f. */
 char sky[G_ASCII_DTOSTR_BUF_SIZE],rim[G_ASCII_DTOSTR_BUF_SIZE],base[G_ASCII_DTOSTR_BUF_SIZE];
 char fill[G_ASCII_DTOSTR_BUF_SIZE],border[G_ASCII_DTOSTR_BUF_SIZE];
 g_ascii_formatd(sky,sizeof sky,"%.4f",.32*header_alpha);
 g_ascii_formatd(rim,sizeof rim,"%.4f",.64*header_alpha);
 g_ascii_formatd(base,sizeof base,"%.4f",.33*header_alpha);
 g_ascii_formatd(fill,sizeof fill,"%.4f",header_alpha);
 g_ascii_formatd(border,sizeof border,"%.4f",liquid?.08*header_alpha:.08);
 g_autofree char *sheen=liquid?g_strdup_printf(
     ".dw-compact headerbar{background-image:linear-gradient(160deg,rgba(209,227,255,%s),transparent 64%%);"
     "box-shadow:inset 0 1px 2px rgba(233,243,255,%s),inset 0 -1px 1px rgba(116,146,219,%s);}"
     ".dw-compact headerbar button.titlebutton.maximize{background-color:#57bb5b;}"
     ".dw-compact headerbar button.titlebutton{background-image:linear-gradient(153deg,rgba(255,255,255,.52),rgba(255,255,255,0) 45%%,rgba(255,255,255,0) 72%%,rgba(255,255,255,.18));"
     "box-shadow:inset 0 1px 1px rgba(255,255,255,.32);"
     "transition:box-shadow 190ms ease-out,background-color 140ms ease-out;}"
     ".dw-compact headerbar button.titlebutton:hover{box-shadow:inset 0 1px 0 rgba(255,255,255,.65),0 0 0 3px rgba(189,216,255,.28);}"
     ".dw-compact headerbar button.titlebutton:active{box-shadow:inset 0 1px 4px rgba(17,26,58,.4);}",
     sky,rim,base):g_strdup("");
 char *css=enabled?g_strdup_printf(
 ".dw-compact,.dw-compact decoration{background-color:transparent;}"
 ".dw-compact{border-radius:12px;color:%s;}"
 ".dw-compact headerbar{min-height:34px;padding:4px 10px;background-image:none;background-color:rgba(%d,%d,%d,%s);color:%s;border:0;border-bottom:1px solid rgba(%s,%s);box-shadow:none;border-radius:12px 12px 0 0;}"
 ".dw-compact.maximized headerbar{border-radius:0;}"
 ".dw-compact headerbar .title,.dw-compact headerbar .subtitle{font-size:12px;font-weight:normal;color:%s;opacity:0;}"
 ".dw-compact headerbar button{min-height:24px;min-width:24px;padding:0 3px;background-image:none;background-color:transparent;border:0;color:inherit;box-shadow:none;}"
 ".dw-compact headerbar button.titlebutton{min-width:14px;min-height:14px;padding:0;margin:7px 5px;border:1px solid rgba(0,0,0,.08);border-radius:50%%;background-image:none;box-shadow:none;color:transparent;-gtk-icon-source:none;}"
 ".dw-compact headerbar button.titlebutton image{opacity:0;}"
 ".dw-compact headerbar button.titlebutton.minimize{background-color:#ffbd44;}"
 ".dw-compact headerbar button.titlebutton.maximize{background-color:#31c85a;}"
 ".dw-compact headerbar button.titlebutton.close{background-color:#ff615b;}"
 ".dw-compact headerbar button.titlebutton:hover{box-shadow:0 0 0 2px rgba(%s,.15);}"
 ".dw-compact vte-terminal{background-color:transparent;}%s",
 foreground,red,green,blue,fill,foreground,"255,255,255",border,
 foreground,"255,255,255",sheen):g_strdup("");
 if(g_strcmp0(last_css,css)){
  GError *error=NULL;
  if(!gtk_css_provider_load_from_data(provider,css,-1,&error)){g_warning("Iseul terminal CSS: %s",error->message);g_clear_error(&error);}
  g_free(last_css);last_css=g_strdup(css);
 }
 g_free(css);
 container_type=g_type_from_name("GtkContainer");header_type=g_type_from_name("GtkHeaderBar");vte_type=g_type_from_name("VteTerminal");
 GList *windows=gtk_window_list_toplevels();
 for(GList *i=windows;i;i=i->next){
  const char *name=G_OBJECT_TYPE_NAME(i->data);if(strcmp(name,"TerminalWindow"))continue;
  GtkStyleContext *context=gtk_widget_get_style_context(i->data);
  gboolean has=gtk_style_context_has_class(context,"dw-compact");if(enabled&&!has)gtk_style_context_add_class(context,"dw-compact");else if(!enabled&&has)gtk_style_context_remove_class(context,"dw-compact");
  visit(i->data,NULL);
 }
 g_list_free(windows);return G_SOURCE_REMOVE;
}
static void queue(void){if(!pending)pending=g_timeout_add(50,refresh,NULL);}
static void changed(GSettings *s,const char *key,gpointer unused){(void)s;(void)unused;if(!strcmp(key,"theme-enabled")||!strcmp(key,"theme-color-mode")||g_str_has_prefix(key,"terminal-"))queue();}
static void profile_changed(GSettings *s,const char *key,gpointer unused){(void)s;(void)key;(void)unused;queue();}
static gboolean mapped(GSignalInvocationHint *hint,guint count,const GValue *values,gpointer unused){
 (void)hint;(void)unused;if(count){GObject *o=g_value_get_object(values);const char *name=G_OBJECT_TYPE_NAME(o);if(!strcmp(name,"TerminalWindow")||!strcmp(name,"TerminalScreen"))queue();}return TRUE;
}
G_MODULE_EXPORT void gtk_module_init(int *argc,char ***argv){
 (void)argc;(void)argv;if(settings)return;
 g_autofree char *dir=g_strdup(g_getenv("DESKTOP_WIDGETS_SCHEMA_DIR"));if(!dir)return;
 /* Never pass this module to GUI apps launched from an interactive shell. */
 const char *previous=g_getenv("DESKTOP_WIDGETS_PREVIOUS_GTK_MODULES");
 if(previous&&*previous)g_setenv("GTK_MODULES",previous,TRUE);else g_unsetenv("GTK_MODULES");
 g_unsetenv("DESKTOP_WIDGETS_PREVIOUS_GTK_MODULES");g_unsetenv("DESKTOP_WIDGETS_SCHEMA_DIR");
 GError *error=NULL;GSettingsSchemaSource *source=g_settings_schema_source_new_from_directory(dir,g_settings_schema_source_get_default(),FALSE,&error);
 if(!source){g_warning("Iseul terminal schema: %s",error->message);g_clear_error(&error);return;}
 GSettingsSchema *schema=g_settings_schema_source_lookup(source,"org.gnome.shell.extensions.desktop-widgets-next",FALSE);
 if(!schema||!g_settings_schema_has_key(schema,"terminal-header-transparency")||!g_settings_schema_has_key(schema,"terminal-style")||!g_settings_schema_has_key(schema,"terminal-integration")){if(schema)g_settings_schema_unref(schema);g_settings_schema_source_unref(source);return;}
 settings=g_settings_new_full(schema,NULL,NULL);
 g_settings_schema_unref(schema);g_settings_schema_source_unref(source);

 profiles=g_settings_new("org.gnome.Terminal.ProfilesList");g_signal_connect(profiles,"changed",G_CALLBACK(profile_changed),NULL);
 provider=gtk_css_provider_new();gtk_style_context_add_provider_for_screen(gdk_screen_get_default(),provider,801);
 g_signal_connect(settings,"changed",G_CALLBACK(changed),NULL);
 window_type=gtk_widget_get_type();gpointer klass=g_type_class_ref(window_type);g_signal_add_emission_hook(g_signal_lookup("map",window_type),0,mapped,NULL,NULL);g_type_class_unref(klass);queue();
}
