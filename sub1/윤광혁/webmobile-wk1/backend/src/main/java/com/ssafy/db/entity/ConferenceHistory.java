/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  javax.persistence.Column
 *  javax.persistence.Entity
 *  javax.persistence.Table
 */
package com.ssafy.db.entity;

import com.ssafy.db.entity.BaseEntity;
import java.time.LocalDateTime;
import javax.persistence.Column;
import javax.persistence.Entity;
import javax.persistence.Table;

@Entity
@Table(name="conference_history")
public class ConferenceHistory
extends BaseEntity {
    @Column(name="conference_id", nullable=false)
    private Long conferenceId;
    @Column(name="user_id", nullable=false)
    private Long userId;
    @Column(nullable=false)
    private Integer action;
    @Column(name="inserted_time", nullable=false)
    private LocalDateTime insertedTime;

    public Long getConferenceId() {
        return this.conferenceId;
    }

    public Long getUserId() {
        return this.userId;
    }

    public Integer getAction() {
        return this.action;
    }

    public LocalDateTime getInsertedTime() {
        return this.insertedTime;
    }

    public void setConferenceId(Long conferenceId) {
        this.conferenceId = conferenceId;
    }

    public void setUserId(Long userId) {
        this.userId = userId;
    }

    public void setAction(Integer action) {
        this.action = action;
    }

    public void setInsertedTime(LocalDateTime insertedTime) {
        this.insertedTime = insertedTime;
    }
}

