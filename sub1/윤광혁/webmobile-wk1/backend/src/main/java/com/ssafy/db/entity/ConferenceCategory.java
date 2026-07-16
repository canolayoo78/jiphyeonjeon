/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  javax.persistence.Column
 *  javax.persistence.Entity
 */
package com.ssafy.db.entity;

import com.ssafy.db.entity.BaseEntity;
import javax.persistence.Column;
import javax.persistence.Entity;

@Entity
public class ConferenceCategory
extends BaseEntity {
    @Column(nullable=false, length=30)
    private String name;

    public String getName() {
        return this.name;
    }

    public void setName(String name) {
        this.name = name;
    }
}

