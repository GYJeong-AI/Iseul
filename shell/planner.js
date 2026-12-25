import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import {PopupAnimation} from 'resource:///org/gnome/shell/ui/boxpointer.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Popup from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {PopupGlass} from '../platform/core/popupGlass.js';
import {pageSize,visibleTasks} from './tasks.js';
import {TodoStore} from '../platform/core/todoStore.js';
import {animateEnabled} from './motion.js';
import {Tile,Pager,box,label,action,rowButton,write,center} from './kit.js';

export class Calendar extends Tile {
    constructor(context) {
        super(context,'calendar','Calendar');
        this.grid=new St.Widget({layout_manager:new Clutter.GridLayout(),x_expand:true});
        this.actor.add_child(this.grid);
        this.cells=[];
        for(let i=0;i<49;i++) {
            const cell=label('','dwn-date',true);
            this.cells.push(cell);
            this.grid.layout_manager.attach(cell,i%7,Math.floor(i/7),1,1);
        }
        this.watch(['calendar-week-start','calendar-highlight-today','widget-scale'],()=>this.refresh());
        this.life.add(context.adapter.connectResume(()=>this.refresh()));
        try {
            const zone=Gio.File.new_for_path('/etc/localtime').monitor_file(Gio.FileMonitorFlags.NONE,null);
            this.life.add(()=>zone.cancel());
            this.life.connect(zone,'changed',()=>this.refresh());
        } catch { /* Date is also refreshed on resume and at local midnight. */ }
        this.refresh();
    }
    onActivity(active) {
        this.life.cancel(this.timer);
        if(active) this.refresh();
    }
    refresh() {
        const now=new Date(), month=now.getMonth(), year=now.getFullYear();
        const start=this.settings.get_int('calendar-week-start');
        const today=this.settings.get_boolean('calendar-highlight-today');
        const first=(new Date(year,month,1).getDay()+7-start)%7;
        const count=new Date(year,month+1,0).getDate();
        write(this.title,this.t(now.toLocaleString('en-US',{month:'long'}),(month+1)+'월',(month+1)+'月'));
        const days=this.t('SMTWTFS','일월화수목금토','日月火水木金土');
        for(let i=0;i<this.cells.length;i++) {
            const cell=this.cells[i], day=i-6-first;
            const valid=day>0 && day<=count;
            const text=i<7?days[(i+start)%7]:valid?String(day):'';
            write(cell,text);
            cell.visible=i<7 || Math.floor((i-7)/7)<Math.ceil((first+count)/7);
            cell.style_class='dwn-date'+(i<7?' dwn-week':today&&day===now.getDate()?' dwn-today':'');
            cell.set_style('padding:'+Math.round(5*this.settings.get_double('widget-scale'))+'px 0;');
        }
        this.life.cancel(this.timer);
        if(this.active) {
            const next=new Date(year,month,now.getDate()+1,0,0,1);
            this.timer=this.life.timeout(Math.max(1000,next-now),()=>this.refresh());
        }
    }
}

export class Tasks extends Tile {
    constructor(context) {
        super(context,'todo','To-do');
        this.store=new TodoStore();
        this.rows=new Map();
        this.edit.accessible_name=this.t('Task actions','할 일 메뉴','タスクメニュー');
        this.actor.connect('key-press-event',(_a,event)=>{
            const key=event.get_key_symbol();
            const control=event.get_state()&Clutter.ModifierType.CONTROL_MASK;
            const focus=global.stage.get_key_focus();
            if(control && key===Clutter.KEY_n){
                if(!this.editor.visible)this.editTask();
                return Clutter.EVENT_STOP;
            }
            // Never intercept text editing shortcuts in either entry.
            if(control && key===Clutter.KEY_z && this.canUndo() &&
               !(event.get_state()&Clutter.ModifierType.SHIFT_MASK) &&
               !this.editor.visible && !this.searchRow.visible) {
                this.commit({type:'undo'});
                return Clutter.EVENT_STOP;
            }
            if(key===Clutter.KEY_Escape && this.editor.visible && focus&&this.editor.contains(focus)) {
                if(this.confirming)this.disarm();
                else this.closeEditor();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this.searchRow=box();
        this.search=new St.Entry({hint_text:this.t('Find tasks','할 일 검색','タスクを検索'),
            can_focus:true,x_expand:true,style_class:'dwn-input'});
        this.search.accessible_name=this.search.hint_text;
        this.search.clutter_text.set_max_length(150);
        this.searchRow.add_child(this.search);
        this.exitSearch=action('window-close-symbolic',this.t('Close search','검색 닫기','検索を閉じる'),()=>this.endSearch());
        this.searchRow.add_child(this.exitSearch);
        this.searchRow.hide();
        this.actor.add_child(this.searchRow);
        this.search.clutter_text.connect('text-changed',()=>this.filter());
        this.search.clutter_text.connect('activate',()=>this.filter(true));
        this.actor.connect('key-press-event',(_a,event)=>{
            if(event.get_key_symbol()===Clutter.KEY_f && (event.get_state()&Clutter.ModifierType.CONTROL_MASK)) {
                this.startSearch();
                return Clutter.EVENT_STOP;
            }
            if(event.get_key_symbol()===Clutter.KEY_Escape && this.searchRow.visible){
                this.endSearch();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this.editor=box();
        this.input=new St.Entry({hint_text:this.t('New task','할 일 입력','タスクを入力'),
            can_focus:true,x_expand:true,style_class:'dwn-input'});
        this.input.clutter_text.set_max_length(500);
        this.input.accessible_name=this.input.hint_text;
        this.input.clutter_text.connect('activate',()=>this.submit());
        this.input.clutter_text.connect('key-press-event',(_a,event)=>{
            if(event.get_key_symbol()!==Clutter.KEY_Escape) return Clutter.EVENT_PROPAGATE;
            if(this.confirming)this.disarm();
            else this.closeEditor();
            return Clutter.EVENT_STOP;
        });
        this.remove=action('user-trash-symbolic',this.t('Delete task','할 일 삭제','タスクを削除'),()=>this.requestRemoval());
        this.remove.hide();
        this.editor.add_child(this.remove);
        this.editor.add_child(this.input);
        this.saveEdit=action('object-select-symbolic',this.t('Save','저장','保存'),()=>this.submit());
        this.cancelEdit=action('window-close-symbolic',this.t('Cancel','취소','キャンセル'),()=>this.closeEditor());
        this.editor.add_child(this.saveEdit);
        this.editor.add_child(this.cancelEdit);
        this.editor.add_style_class_name('dwn-task-editor');
        this.input.clutter_text.connect('text-changed',()=>this.disarm());
        this.editor.hide();
        this.actor.add_child(this.editor);
        this.message=label(this.t('Loading…','불러오는 중…','読み込み中…'),'dwn-muted');
        this.notice=box();
        this.message.x_expand=true;
        this.notice.add_child(this.message);
        this.reload=action('view-refresh-symbolic',this.t('Reload tasks','다시 불러오기','再読み込み'),()=>this.read(true));
        this.reload.hide();
        this.notice.add_child(this.reload);
        this.actor.add_child(this.notice);
        this.list=box(true,'dwn-list');
        this.actor.add_child(this.list);
        this.pager=new Pager(this,pageSize,()=>this.render());
        this.find=action('system-search-symbolic',this.search.accessible_name,()=>this.startSearch());
        this.pager.actor.insert_child_at_index(this.find,0);
        this.actor.add_child(this.pager.actor);
        this.life.add(()=>this.store.destroy());
        this.read(true);
    }
    buildMenu() {
        const menu=new Popup.PopupMenu(this.edit,.5,St.Side.TOP);
        this.menu=menu;
        Main.uiGroup.add_child(menu.actor);
        menu.actor.hide();
        const manager=new Popup.PopupMenuManager(this.edit);
        manager.addMenu(menu);
        this.life.add(()=>{
            menu.close(false);
            this.popup?.destroy();
            manager.removeMenu(menu);
            menu.destroy();
        });
        const item=(name,icon,go)=>menu.addAction(name,()=>{
            menu.close(false);
            if(!this.life.destroyed)go();
        },icon+'-symbolic');
        const t=this.t;
        this.add=item(t('Add task','할 일 추가','タスクを追加'),'list-add',()=>{
            if(this.editor.visible)this.closeEditor();
            else this.editTask();
        });
        this.undo=item(t('Undo','되돌리기','元に戻す'),'edit-undo',()=>this.commit({type:'undo'}));
        this.history=item(t('Completed tasks','완료 기록','完了履歴'),'document-open-recent',()=>{
            if(!this.available())return;
            this.showCompleted=!this.showCompleted;
            this.pager.index=0;
            this.render();
            this.edit.grab_key_focus();
        });
        this.lookup=item(this.search.accessible_name,'system-search',()=>this.startSearch());
        menu.addMenuItem(new Popup.PopupSeparatorMenuItem());
        this.options=item(t('Task settings','할 일 설정','タスク設定'),'preferences-system',()=>this.context.open('todo'));
        const material=()=>{
            if(this.settings.get_boolean('theme-enabled')){
                if(!this.popup)this.popup=new PopupGlass(menu,this.settings,this.context.adapter,
                    this.context.reportError,'topbar',{compact:true});
            } else if(this.popup){
                this.popup.destroy();
                this.popup=null;
            }
        };
        this.watch(['theme-enabled'],material);
        material();
        this.life.connect(menu,'open-state-changed',(_menu,open)=>{
            if(open)this.edit.add_style_pseudo_class('checked');
            else this.edit.remove_style_pseudo_class('checked');
        });
    }
    available() {
        return this.store.ready&&!this.store.busy&&!this.blocked&&!this.saving;
    }
    canUndo() {
        return this.available() && !!this.undoState && this.undoState.revision===this.store.data.revision;
    }
    openOptions() {
        if(!this.menu)this.buildMenu();
        if(this.menu.isOpen){this.menu.close();return;}
        this.disarm();
        const t=this.t;
        const labels={
            delete:t('Undo deletion','삭제 되돌리기','削除を元に戻す'),
            complete:t('Undo completion','완료 되돌리기','完了を元に戻す'),
            restore:t('Undo restore','복원 되돌리기','復元を元に戻す'),
            edit:t('Undo edit','수정 되돌리기','編集を元に戻す'),
            add:t('Undo addition','추가 되돌리기','追加を元に戻す'),
        };
        const canUndo=this.canUndo();
        write(this.undo.label,(canUndo&&labels[this.undoState.kind])||t('Undo','되돌리기','元に戻す'));
        write(this.history.label,this.showCompleted?t('Pending tasks','진행 중인 할 일','進行中のタスク'):
            t('Completed tasks','완료 기록','完了履歴'));
        this.history.setIcon(this.showCompleted?'view-list-symbolic':'document-open-recent-symbolic');
        const editing=this.editor.visible;
        write(this.add.label,editing?t('Close editor','편집 닫기','編集を閉じる'):t('Add task','할 일 추가','タスクを追加'));
        this.add.setIcon(editing?'window-close-symbolic':'list-add-symbolic');
        const enable=(item,on)=>{
            item.setSensitive(on);
            item.opacity=on?255:132;
        };
        for(const it of [this.add,this.history,this.lookup])enable(it,this.available() && (!editing||it===this.add));
        enable(this.undo,canUndo&&!editing);
        const transition=this.popup?.canFold()?PopupAnimation.FADE:PopupAnimation.FULL;
        this.menu.open(animateEnabled(this.settings)?transition:PopupAnimation.NONE);
    }
    disarm() {
        if(!this.confirming)return;
        this.confirming=false;
        this.remove.remove_style_class_name('dwn-danger');
        this.remove.accessible_name=this.t('Delete task','할 일 삭제','タスクを削除');
        this.saveEdit.show();
        if(!this.blocked)this.notice.hide();
    }
    requestRemoval() {
        if(!this.available()||!this.editId||!this.editor.visible)return;
        if(this.confirming) {
            this.commit({type:'delete',id:this.editId});
            return;
        }
        this.confirming=true;
        this.saveEdit.hide();
        this.remove.add_style_class_name('dwn-danger');
        this.remove.accessible_name=this.t('Confirm deletion','삭제 확인','削除を確定');
        this.error(this.t('Press delete again to remove','다시 누르면 삭제됩니다','もう一度押して削除'));
        this.remove.grab_key_focus();
    }
    view() {
        return {search:this.search.get_text(),active_page:this.showCompleted?0:this.pager.index,
            completed_page:this.showCompleted?this.pager.index:0};
    }
    async read(reset=false) {
        if(this.saving || (this.blocked && !reset)) return;
        this.life.cancel(this.delay);
        const editing=this.editId;
        try {
            const old=this.store.data?.revision;
            const next=await (reset ? this.store.load(this.view()) : this.store.browse(this.view()));
            if(!next || this.life.destroyed)return;
            if(this.undoState?.revision!==next.revision)this.undoState=null;
            this.blocked=false;
            this.reload.hide();
            this.render();
            if(reset && editing && old!==next.revision && editing===this.editId && this.editor.visible) {
                // Never reapply an old edit to a row changed by another writer.
                this.disarm();
                this.remove.hide();
                this.editId=null;
                this.error(this.t('Text kept as a new draft','새 할 일 초안으로 보존했습니다','下書きとして保存しました'));
                this.context.adapter.focus(this.input.clutter_text);
            }
        } catch(e) {this.failed(e);}
    }
    failed(error) {
        if(this.life.destroyed)return;
        const msg={
            Conflict:this.t('Changed elsewhere · Reload','파일 변경됨 · 새로고침','変更あり · 再読み込み'),
            Full:this.t('Active limit is 1,000','할 일은 최대 1,000개입니다','上限は1,000件です'),
            Large:this.t('Over 8 MiB · File kept','8MiB 초과 · 원본 유지','8MiB超 · 元データ保持'),
            Unsafe:this.t('Check file permissions','파일 권한을 확인하세요','権限を確認してください'),
            Locked:this.t('Busy · Try again','사용 중 · 다시 시도하세요','使用中 · 再試行'),
            Invalid:this.t('Invalid file · Original kept','파일 오류 · 원본 유지','ファイル異常 · 元データ保持'),
        }[error.message];
        this.blocked=!this.store.ready || !['Full','Input','Locked'].includes(error.message);
        this.reload.visible=this.blocked;
        this.error(msg??this.t('File error · Reload','파일 오류 · 다시 불러오기','ファイルエラー · 再読み込み'));
        if(this.blocked && !msg) this.context.reportError('Task update failed',error,false);
    }
    startSearch() {
        if(!this.store.ready || this.blocked || this.saving)return;
        this.searchRow.show();
        this.find.hide();
        this.context.adapter.focus(this.search.clutter_text);
    }
    endSearch() {
        this.searchRow.hide();
        this.find.show();
        this.search.set_text('');
        this.title.grab_key_focus();
        this.filter(true);
    }
    filter(immediate=false) {
        this.life.cancel(this.delay);
        this.pager.index=0;
        if(!this.store.ready || this.saving || this.blocked)return;
        if(immediate)this.read();
        else this.delay=this.life.timeout(150,()=>this.read());
    }
    editTask(task) {
        if(!this.available())return;
        if(this.editId&&this.editor.visible){
            if(this.rows.get(this.editId)?.task.text!==this.input.get_text()){
                this.error(this.t('Save or cancel the edit first','먼저 저장하거나 취소하세요','先に保存またはキャンセルしてください'));
                this.context.adapter.focus(this.input.clutter_text);
                return;
            }
        }
        this.disarm();
        if(!task && this.editor.visible && !this.editId) { this.closeEditor(); return; }
        if(this.editor.visible && !this.editId) this.draft=this.input.get_text();
        this.editId=task?.id;
        this.remove.visible=!!task;
        this.input.accessible_name=task?this.t('Edit task','할 일 수정','タスクを編集'):this.input.hint_text;
        this.input.set_text(task?.text ?? this.draft ?? '');
        this.editor.show();
        this.context.adapter.focus(this.input.clutter_text);
    }
    closeEditor() {
        this.disarm();
        if(!this.editId) this.draft=this.input.get_text();
        this.editor.hide();
        this.editId=null;
        this.edit.grab_key_focus();
    }
    submit() {
        if(this.confirming){this.disarm();return;}
        const text=this.input.get_text().trim();
        if(!text || text.length>500) {
            this.error(this.t('Enter 1–500 characters','1~500자로 입력하세요','1〜500文字で入力'));
            return;
        }
        this.commit({type:this.editId?'edit':'add',text,id:this.editId});
    }
    error(message) {
        if(this.life.destroyed) return;
        write(this.message,message);
        this.notice.show();
    }
    async commit(action) {
        if(!this.store.ready || this.saving || this.blocked) return;
        this.life.cancel(this.delay);
        this.saving=true;
        try {
            const current=this.input.get_text();
            const view=this.view();
            const before=this.store.data.revision;
            const done=!!this.showCompleted;
            const page=this.pager.index;
            const undo=this.undoState;
            if(action.type==='undo'){
                if(!undo || undo.revision!==before || this.editor.visible)throw Error('Conflict');
                if(undo.firstId)await this.store.apply({type:'delete',id:undo.firstId},view);
                else await this.store.undo(before,undo.previous,view);
            } else await this.store.apply(action,view);
            if(this.life.destroyed)return;
            const {revision,undoRevision,active}=this.store.data;
            const firstId=before==='missing' && action.type==='add' ? active[0]?.id : null;
            this.undoState=action.type!=='undo'&&(undoRevision||firstId)?
                {revision,previous:undoRevision,kind:action.type,done,page,firstId}:null;
            if(action.type==='undo') {
                this.showCompleted=undo.done;
                this.pager.index=undo.page;
                this.edit.grab_key_focus();
            }
            if(action.type==='delete'&&action.id===this.editId) {
                if(current===this.input.get_text()){
                    this.closeEditor();
                    this.input.set_text('');
                } else {
                    // New input during an asynchronous delete is a draft,
                    // never a second mutation of an ID that no longer exists.
                    this.disarm();
                    this.remove.hide();
                    this.editId=null;
                    this.input.accessible_name=this.input.hint_text;
                }
            }
            if(['add','edit'].includes(action.type)) {
                if(current===this.input.get_text() && this.editId===action.id) {
                    this.input.set_text('');
                    this.closeEditor();
                }
                this.showCompleted=false;
                if(action.type==='add') {
                    this.searchRow.hide();
                    this.search.set_text('');
                    this.pager.index=Math.floor((this.store.data.activeTotal-1)/this.pager.limit);
                }
            }
            const row=this.rows.get(action.id);
            const duration=this.settings.get_int('todo-animation-ms');
            if(action.type==='complete' && row && duration && animateEnabled(this.settings)) {
                row.ease({opacity:0,translation_x:10,duration,mode:Clutter.AnimationMode.EASE_OUT_QUAD});
                this.life.timeout(duration,()=>{this.saving=false; this.render();});
                return;
            }
            this.saving=false;
            this.render();
        } catch(e) {
            this.saving=false;
            this.failed(e);
        }
    }
    makeRow(task) {
        const row=box(false,'dwn-task');
        const history=this.showCompleted;
        const toggle=action(history?'edit-undo-symbolic':'radio-symbolic',
            (history?this.t('Restore','복원','復元'):this.t('Complete','완료','完了'))+' '+task.text,
            ()=>{
                if(!history && this.editId===task.id && this.editor.visible){
                    if(this.input.get_text()!==row.task.text){
                        this.error(this.t('Save or cancel the edit first','먼저 저장하거나 취소하세요','先に保存またはキャンセルしてください'));
                        this.context.adapter.focus(this.input.clutter_text);
                        return;
                    }
                    this.closeEditor();
                }
                this.commit({type:history?'restore':'complete',id:task.id});
            });
        row.add_child(toggle);
        const text=label(task.text,'',true);
        const button=rowButton(task.text,()=>{
            if(history) this.error(new Date(row.task.completedAt).toLocaleString());
            else this.editTask(row.task);
        });
        button.child=text;
        // A long task must never push the editor or page controls off screen.
        // Preserve the entire string in the editable field and accessibility tree.
        text.clutter_text.line_wrap=false;
        row.add_child(button);
        row.reactive=true;
        row.track_hover=true;
        if(!history) {
            button.connect('key-press-event',(_a,e)=>{
                if(e.get_key_symbol()!==Clutter.KEY_Delete || !this.available())return Clutter.EVENT_PROPAGATE;
                this.editTask(row.task);
                if(this.editId===row.task.id)this.requestRemoval();
                return Clutter.EVENT_STOP;
            });
        }
        row.editButton=button;
        row.completeButton=toggle;
        row.text=text;
        row.history=history;
        return row;
    }
    render() {
        if(!this.store.ready || this.blocked) return;
        if(this.saving)return;
        if(this.store.data.search!==this.search.get_text()){
            if(!this.saving)this.filter(true);
            return;
        }
        const data=this.store.data;
        const start=this.pager.update(this.showCompleted?data.completedTotal:data.activeTotal);
        const items=visibleTasks(data,this.showCompleted,start);
        if(!items) { this.read(); return; }
        this.find.visible=!this.searchRow.visible;
        const keep=new Set(items.map(t=>t.id));
        const focus=global.stage.get_key_focus();
        let restoreFocus=false;
        for(const [id,row] of this.rows) {
            if(keep.has(id) && row.history===this.showCompleted) continue;
            if(focus&&row.contains(focus))restoreFocus=true;
            row.destroy();
            this.rows.delete(id);
        }
        for(const [i,task] of items.entries()) {
            let row=this.rows.get(task.id);
            if(!row) {
                row=this.makeRow(task);
                this.list.add_child(row);
                this.rows.set(task.id,row);
            }
            if(this.list.get_child_at_index(i)!==row)this.list.set_child_at_index(row,i);
            row.task=task;
            write(row.text,task.text);
            row.editButton.accessible_name=this.showCompleted?task.text:
                this.t('Edit or delete','수정 또는 삭제','編集または削除')+' · '+task.text;
            row.completeButton.accessible_name=(this.showCompleted?this.t('Restore','복원','復元'):
                this.t('Complete','완료','完了'))+' '+task.text;
        }
        if(restoreFocus && this.edit.mapped)this.edit.grab_key_focus();
        write(this.title,this.showCompleted?this.t('Done','완료','完了'):this.t('To-do','할 일','タスク'));
        this.notice.visible=!items.length;
        if(!items.length) write(this.message,data.search.trim()?this.t('No matches','검색 결과 없음','見つかりません'):
            this.showCompleted?this.t('No history','완료 기록 없음','履歴なし'):
            this.t('No tasks yet','등록된 할 일이 없습니다','タスクなし'));
    }
}
