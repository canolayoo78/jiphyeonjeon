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
import javax.persistence.Column;
import javax.persistence.Entity;
import javax.persistence.Table;

@Entity
@Table(name="user_conference")
public class UserConference
extends BaseEntity {
    @Column(name="conference_id", nullable=false)
    private Long conferenceId;
    @Column(name="user_id", nullable=false)
    private Long userId;

    public Long getConferenceId() {
        return this.conferenceId;
    }

    public Long getUserId() {
        return this.userId;
    }

    public void setConferenceId(Long conferenceId) {
        this.conferenceId = conferenceId;
    }

    public void setUserId(Long userId) {
        this.userId = userId;
    }
}

